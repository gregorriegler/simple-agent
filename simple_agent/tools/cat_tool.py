from ..application.tool_library import ToolArgument, ToolArguments
from ..application.tool_results import SingleToolResult, ToolResultStatus
from .base_tool import BaseTool


class CatTool(BaseTool):
    name = "cat"
    description = (
        "Display the whole file. "
        "Use line_range only for files too large to read in one call."
    )
    arguments = ToolArguments(
        header=[
            ToolArgument(
                name="filename",
                type="string",
                required=True,
                description="Path to the file to display",
            ),
            ToolArgument(
                name="line_range",
                type="string",
                required=False,
                description="Only for very large files: 'start-end' (e.g., '200-400')",
            ),
        ]
    )
    examples = [
        {
            "reasoning": "I want to display a file to see its contents.",
            "filename": "myfile.txt",
            "result": "Line 1 of file\nLine 2 of file",
        },
        {"filename": "huge_dataset.csv", "line_range": "200-400"},
    ]

    def _parse_arguments(self, call):
        named = call.named_arguments
        filename = named.get("filename")
        if not filename:
            return None, None, "STDERR: cat: missing file operand"
        line_range = named.get("line_range") or None
        return filename, line_range, None

    def _validate_range(self, line_range):
        try:
            start_line, end_line = map(int, line_range.split("-"))
        except ValueError:
            return (
                None,
                None,
                f"STDERR: Invalid range format '{line_range}'. Use format 'start-end' (e.g., '1-5')",
            )

        if start_line > end_line:
            return (
                None,
                None,
                f"STDERR: Start line ({start_line}) cannot be greater than end line ({end_line})",
            )

        return start_line, end_line, None

    async def execute(self, call):
        filename, line_range, error = self._parse_arguments(call)
        if error:
            return SingleToolResult(error, status=ToolResultStatus.FAILURE)

        if line_range:
            start_line, end_line, error = self._validate_range(line_range)
            if error:
                return SingleToolResult(error, status=ToolResultStatus.FAILURE)
            output, success = self._read_file_range(filename, start_line, end_line)
            status = ToolResultStatus.SUCCESS if success else ToolResultStatus.FAILURE
            return SingleToolResult(output, status=status)

        result = await self.run_command_async("cat", [filename])
        status = (
            ToolResultStatus.SUCCESS if result["success"] else ToolResultStatus.FAILURE
        )
        return SingleToolResult(result["output"], status=status)

    def _read_file_range(self, filename, start_line, end_line):
        try:
            with open(filename, encoding="utf-8") as f:
                lines = f.readlines()

            if not lines:
                return "", True

            start_idx = start_line - 1
            end_idx = min(end_line, len(lines))

            if start_idx >= len(lines):
                return "", True

            return "".join(lines[start_idx:end_idx]).rstrip("\n"), True

        except FileNotFoundError:
            return f"STDERR: cat: '{filename}': No such file or directory", False
        except Exception as e:
            return f"STDERR: cat: '{filename}': {str(e)}", False
