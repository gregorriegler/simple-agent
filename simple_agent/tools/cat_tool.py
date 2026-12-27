import io

from ..application.tool_library import ToolArgument, ToolArguments
from ..application.tool_results import SingleToolResult, ToolResultStatus
from .base_tool import BaseTool


class CatTool(BaseTool):
    name = "cat"
    description = (
        "Display the whole file. "
        "The content is framed by '@@ lines 1-2 @@' and '@@ end lines 1-2 @@' markers "
        "that name the lines shown and are not part of the file. "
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
            "result": "@@ lines 1-2 @@\nLine 1 of file\nLine 2 of file\n@@ end lines 1-2 @@",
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
        if not result["success"]:
            return SingleToolResult(result["output"], status=ToolResultStatus.FAILURE)
        content = self._with_plain_line_endings(result["output"])
        if not content:
            return SingleToolResult("")
        return SingleToolResult(self._frame(content, 1, content.count("\n") + 1))

    @staticmethod
    def _with_plain_line_endings(text):
        return io.StringIO(text, newline=None).read().rstrip("\n")

    def _read_file_range(self, filename, start_line, end_line):
        try:
            with open(filename, encoding="utf-8") as f:
                lines = f.readlines()

            last_line = min(end_line, len(lines))
            if start_line > last_line:
                return "", True

            content = "".join(lines[start_line - 1 : last_line]).rstrip("\n")
            return self._frame(content, start_line, last_line), True

        except FileNotFoundError:
            return f"STDERR: cat: '{filename}': No such file or directory", False
        except Exception as e:
            return f"STDERR: cat: '{filename}': {str(e)}", False

    @staticmethod
    def _frame(content, first_line, last_line):
        shown = f"lines {first_line}-{last_line}"
        return f"@@ {shown} @@\n{content}\n@@ end {shown} @@"
