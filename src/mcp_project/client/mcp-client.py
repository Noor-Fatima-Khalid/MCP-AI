"""Interactive MCP host that answers questions with Gemini and server tools."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from datetime import timedelta
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError
from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_types import (
    BlobResourceContents,
    ElicitRequestParams,
    ElicitResult,
    TextContent,
    TextResourceContents,
)

from mcp_project.time_context import clock_instruction, this_week

load_dotenv()

PRIMARY_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-4-hydrogen"
MAX_TOOL_TURNS = 10
READ_RESOURCE = "read_resource"
_active_model = PRIMARY_MODEL


def log(message: str) -> None:
    """Write a debug line to stderr. Stdout is reserved for the MCP host UI."""
    print(f"[client] {message}", file=sys.stderr, flush=True)


async def elicit(_context: Any, params: ElicitRequestParams) -> ElicitResult:
    """Ask on the terminal and advertise form and URL elicitation."""
    log(f"elicitation mode={params.mode}")
    print(f"\n{params.message}", flush=True)
    if params.mode == "url":
        print(params.url, flush=True)
        answer = (await asyncio.to_thread(input, "Open that URL? [y/N] ")).strip().lower()
        action = "accept" if answer == "y" else "decline"
        return ElicitResult(action=action)
    properties = params.requested_schema.get("properties", {})
    content: dict[str, str] = {}
    for name in properties:
        content[name] = (await asyncio.to_thread(input, f"{name}: ")).strip()
    return ElicitResult(action="accept", content=content)


def server_params(server_script_path: str) -> StdioServerParameters:
    """Describe the subprocess that runs an MCP server."""
    if server_script_path.endswith(".py"):
        command = sys.executable
    elif server_script_path.endswith(".js"):
        command = "node"
    else:
        raise ValueError("Server script must be a .py or .js file")

    return StdioServerParameters(command=command, args=[server_script_path])


def _gemini() -> genai.Client:
    if not os.environ.get("GEMINI_API_KEY") and not os.environ.get("GOOGLE_API_KEY"):
        raise RuntimeError("Set GEMINI_API_KEY in the environment or .env.")
    return genai.Client()


def _resource_lines(resources: list[Any], templates: list[Any]) -> list[str]:
    lines = [
        f"- {resource.uri}: {resource.description or 'resource'}"
        for resource in resources
    ]
    lines.extend(
        f"- {template.uri_template}: {template.description or 'resource template'}"
        for template in templates
    )
    return lines


def _system_instruction(resources: list[Any], templates: list[Any]) -> str:
    """Tell the model the clock and which resource answers working hours."""
    catalog = "\n".join(_resource_lines(resources, templates))
    return (
        f"{clock_instruction()}\n"
        "Working hours are a local schedule, not calendar events. "
        f"Call {READ_RESOURCE} for them. "
        "For today's or any day's hours and free time, read "
        "calendar://working_hours and calendar://availability/YYYY-MM-DD. "
        "Do not answer a working-hours question from list_events.\n"
        f"Resources:\n{catalog}"
    )


def _tool_declarations(
    tools: list[Any],
    resources: list[Any],
    templates: list[Any],
) -> list[types.Tool]:
    declarations = [
        types.FunctionDeclaration(
            name=tool.name,
            description=tool.description or "",
            parameters_json_schema=tool.input_schema or {"type": "object", "properties": {}},
        )
        for tool in tools
    ]
    if resources or templates:
        declarations.append(
            types.FunctionDeclaration(
                name=READ_RESOURCE,
                description=(
                    "Read a calendar resource. Use calendar://working_hours for the "
                    "weekly schedule, calendar://availability/YYYY-MM-DD for one day's "
                    "window and free time, and calendar://events/{event_id} for one event."
                ),
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "uri": {
                            "type": "string",
                            "description": "Resource URI, such as calendar://working_hours.",
                        }
                    },
                    "required": ["uri"],
                },
            )
        )
    if not declarations:
        return []
    return [types.Tool(function_declarations=declarations)]


def _visible_text(response: types.GenerateContentResponse) -> str:
    """Collect reply text without touching response.text, which warns on tool calls."""
    if not response.candidates or response.candidates[0].content is None:
        return ""
    parts = response.candidates[0].content.parts or []
    return "\n".join(part.text for part in parts if part.text and not part.thought)


def _call_arguments(call: types.FunctionCall) -> dict[str, Any]:
    if not call.args:
        return {}
    return dict(call.args)


def _is_unavailable(exc: BaseException) -> bool:
    return isinstance(exc, APIError) and exc.code == 503


def _resource_text(result: Any) -> str:
    parts: list[str] = []
    for block in result.contents:
        if isinstance(block, TextResourceContents):
            parts.append(block.text)
        elif isinstance(block, BlobResourceContents):
            parts.append(f"[binary resource {block.mime_type or 'unknown'}]")
    return "\n".join(parts)


async def _read_resource(client: Client, uri: str) -> tuple[bool, str]:
    """Read one resource. Returns whether the read failed and the text to show."""
    log(f"reading resource {uri}")
    try:
        result = await client.read_resource(uri, cache_mode="bypass")
    except MCPError as exc:
        log(f"resource {uri} failed: {exc}")
        return True, str(exc)
    log(f"resource {uri} finished")
    return False, _resource_text(result)


async def _generate(
    gemini: genai.Client,
    contents: list[types.Content],
    tools: list[types.Tool],
    instruction: str,
) -> types.GenerateContentResponse:
    global _active_model
    tool_count = len(tools[0].function_declarations) if tools and tools[0].function_declarations else 0
    config = types.GenerateContentConfig(
        tools=tools or None,
        system_instruction=instruction,
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
    )
    models = [_active_model]
    if _active_model != FALLBACK_MODEL:
        models.append(FALLBACK_MODEL)

    for model in models:
        log(f"calling {model} with {len(contents)} message(s) and {tool_count} tool(s)")
        try:
            response = await asyncio.to_thread(
                gemini.models.generate_content,
                model=model,
                contents=contents,
                config=config,
            )
        except APIError as exc:
            if not _is_unavailable(exc) or model == FALLBACK_MODEL:
                raise
            log(f"{model} returned 503, falling back to {FALLBACK_MODEL}")
            _active_model = FALLBACK_MODEL
            continue
        _active_model = model
        call_names = [call.name for call in (response.function_calls or [])]
        log(f"{model} responded with {len(call_names)} function call(s): {call_names or 'none'}")
        return response
    raise RuntimeError(f"{FALLBACK_MODEL} did not return a response.")


async def process_query(client: Client, query: str) -> str:
    """Answer one question with Gemini, calling MCP tools and resources when asked."""
    log(f"processing query: {query}")
    gemini = _gemini()
    log("loading tools and resources from the server")
    tool_list = await client.list_tools()
    resource_list = await client.list_resources()
    template_list = await client.list_resource_templates()
    resources = list(resource_list.resources)
    templates = list(template_list.resource_templates)
    tools = _tool_declarations(tool_list.tools, resources, templates)
    instruction = _system_instruction(resources, templates)
    log(f"server tools: {[tool.name for tool in tool_list.tools]}")
    log(f"server resources: {[line.removeprefix('- ') for line in _resource_lines(resources, templates)]}")
    contents = [
        types.Content(role="user", parts=[types.Part.from_text(text=query)]),
    ]
    final_text: list[str] = []

    response = await _generate(gemini, contents, tools, instruction)
    for _ in range(MAX_TOOL_TURNS):
        calls = list(response.function_calls or [])
        text = _visible_text(response)
        if text:
            final_text.append(text)
        if not calls:
            return "\n".join(final_text)

        if not response.candidates or response.candidates[0].content is None:
            final_text.append("[Gemini returned a tool call without message content]")
            return "\n".join(final_text)

        response_parts: list[types.Part] = []
        for call in calls:
            arguments = _call_arguments(call)
            if call.name == READ_RESOURCE:
                uri = str(arguments.get("uri", "")).strip()
                failed, body = await _read_resource(client, uri)
                final_text.append(f"[Reading resource {uri}]")
                payload = {"error": body or "Resource read failed."} if failed else {"result": body}
            else:
                log(f"calling server tool {call.name} with {arguments}")
                result = await client.call_tool(call.name or "", arguments)
                log(f"server tool {call.name} finished, error={result.is_error}")
                final_text.append(f"[Calling tool {call.name} with args {arguments}]")
                body = "\n".join(
                    block.text for block in result.content if isinstance(block, TextContent)
                )
                payload = {"error": body or "Tool failed."} if result.is_error else {"result": body}
            response_parts.append(
                types.Part.from_function_response(
                    name=call.name or "",
                    response=payload,
                    id=call.id,
                )
            )

        contents.append(response.candidates[0].content)
        contents.append(types.Content(role="user", parts=response_parts))
        response = await _generate(gemini, contents, tools, instruction)

    final_text.append(_visible_text(response))
    if response.function_calls:
        final_text.append(f"[Stopped after {MAX_TOOL_TURNS} tool-use turns]")
    return "\n".join(part for part in final_text if part)


async def _watch_notifications(client: Client) -> None:
    """Log list_changed and resource-updated notifications for this connection."""
    start, end = this_week()
    uris = ["calendar://working_hours"]
    day = start
    while day < end:
        uris.append(f"calendar://availability/{day.date().isoformat()}")
        day += timedelta(days=1)
    try:
        async with client.listen(
            tools_list_changed=True,
            prompts_list_changed=True,
            resources_list_changed=True,
            resource_subscriptions=uris,
        ) as subscription:
            log(f"listening for list changes and resource updates: {subscription.honored}")
            async for event in subscription:
                log(f"notification {event}")
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log(f"notification listener stopped: {type(exc).__name__}: {exc}")


async def chat_loop(client: Client) -> None:
    """Run an interactive chat loop."""
    print("\nMCP Client Started!")
    print("Type your queries or 'quit' to exit.")

    while True:
        try:
            query = (await asyncio.to_thread(input, "\nQuery: ")).strip()
        except EOFError:
            break

        if query.lower() == "quit":
            log("chat ended")
            break
        if not query:
            log("ignoring empty query")
            continue

        try:
            log("query received")
            response = await process_query(client, query)
            log("query finished")
            print("\n" + response)
        except Exception as exc:
            log(f"query failed: {type(exc).__name__}: {exc}")
            print(f"\nError: {exc}")


async def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: uv run src/mcp_project/client/mcp-client.py <path_to_server_script>")
        sys.exit(1)

    params = server_params(sys.argv[1])
    log(f"starting server: {params.command} {params.args}")
    async with Client(stdio_client(params), elicitation_callback=elicit) as client:
        log("server process started, waiting for the tool list")
        tool_list = await client.list_tools()
        resource_list = await client.list_resources()
        template_list = await client.list_resource_templates()
        tool_names = [tool.name for tool in tool_list.tools]
        resource_names = [resource.uri for resource in resource_list.resources]
        resource_names.extend(template.uri_template for template in template_list.resource_templates)
        log(f"connected, tools: {tool_names}")
        log(f"connected, resources: {resource_names}")
        print("\nConnected to server with tools:", tool_names)
        print("Resources:", resource_names)
        watch = asyncio.create_task(_watch_notifications(client))
        try:
            await chat_loop(client)
        finally:
            watch.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watch


if __name__ == "__main__":
    asyncio.run(main())
