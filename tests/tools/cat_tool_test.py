import pytest

from simple_agent.application.tool_library import ToolCall
from simple_agent.tools.cat_tool import CatTool
from tests.test_helpers import create_temp_file, verify_tool
from tests.tool_calls import cat

pytestmark = pytest.mark.asyncio


async def test_cat_tool_single_file(tmp_path, tool_library):
    temp_file = create_temp_file(
        tmp_path, "test.txt", "Hello world\nSecond line\nThird line"
    )

    await verify_tool(tool_library, cat(str(temp_file)))


async def test_cat_tool_nonexistent_file(tool_library):
    await verify_tool(tool_library, cat("/nonexistent/file.txt"))


async def test_cat_tool_empty_file(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "empty.txt", "")

    await verify_tool(tool_library, cat(str(temp_file)))


async def test_cat_tool_empty_file_with_range(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "empty.txt", "")

    await verify_tool(tool_library, cat(str(temp_file), "1-5"))


async def test_cat_tool_with_special_characters(tmp_path, tool_library):
    special_file = create_temp_file(
        tmp_path, "special-file_name.txt", "Content with special chars: !@#$%^&*()"
    )

    await verify_tool(tool_library, cat(str(special_file)))


async def test_cat_tool_single_line_from_beginning(tmp_path, tool_library):
    temp_file = create_temp_file(
        tmp_path, "single_line_test.txt", "first line content\nsecond line\nthird line"
    )

    await verify_tool(tool_library, cat(str(temp_file), "1-1"))


async def test_cat_tool_multiple_lines_from_beginning(tmp_path, tool_library):
    temp_file = create_temp_file(
        tmp_path,
        "multiple_lines_test.txt",
        "first line content\nsecond line\nthird line\nfourth line",
    )

    await verify_tool(tool_library, cat(str(temp_file), "1-3"))


async def test_cat_tool_specific_line_range(tmp_path, tool_library):
    content = "\n".join([f"Line {i} content" for i in range(1, 16)])
    temp_file = create_temp_file(tmp_path, "range_test.txt", content)

    await verify_tool(tool_library, cat(str(temp_file), "5-10"))


async def test_cat_tool_invalid_range_format(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "test.txt", "line 1\nline 2\nline 3")

    await verify_tool(tool_library, cat(str(temp_file), "abc-def"))


async def test_cat_tool_reversed_range(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "test.txt", "line 1\nline 2\nline 3")

    await verify_tool(tool_library, cat(str(temp_file), "10-5"))


async def test_cat_tool_range_beyond_file_length(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "test.txt", "line 1\nline 2\nline 3")

    await verify_tool(tool_library, cat(str(temp_file), "100-200"))


async def test_cat_tool_file_with_spaces(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "file with spaces.txt", "line 1\nline 2")

    await verify_tool(tool_library, cat(str(temp_file)))


async def test_cat_tool_range_with_spaces(tmp_path, tool_library):
    temp_file = create_temp_file(tmp_path, "range spaces.txt", "first\nsecond\nthird")

    await verify_tool(tool_library, cat(str(temp_file), "1 - 2"))


async def test_cat_tool_nonexistent_file_with_range(tool_library):
    await verify_tool(tool_library, cat("/nonexistent/file.txt", "1-5"))


async def test_cat_tool_with_range_no_line_numbers(tmp_path, tool_library):
    temp_file = create_temp_file(
        tmp_path, "test.txt", "Hello world\nSecond line\nThird line"
    )

    await verify_tool(tool_library, cat(str(temp_file), "1-2"))


async def test_cat_tool_offers_no_line_numbers_flag():
    names = [argument.name for argument in CatTool.arguments]

    assert names == ["filename", "line_range"]


async def test_cat_tool_frames_the_whole_file_with_its_line_range(tmp_path):
    temp_file = create_temp_file(tmp_path, "notes.md", "hello\nworld\n")

    result = await CatTool().execute(ToolCall("cat", {"filename": str(temp_file)}))

    assert result.message == "@@ lines 1-2 @@\nhello\nworld\n@@ end lines 1-2 @@"


async def test_cat_tool_frames_a_range_with_the_lines_actually_shown(tmp_path):
    temp_file = create_temp_file(tmp_path, "notes.md", "one\ntwo\nthree")

    result = await CatTool().execute(
        ToolCall("cat", {"filename": str(temp_file), "line_range": "2-9"})
    )

    assert result.message == "@@ lines 2-3 @@\ntwo\nthree\n@@ end lines 2-3 @@"


@pytest.mark.parametrize("line_range", [None, "1-2"])
async def test_cat_tool_shows_windows_line_endings_as_plain_ones(tmp_path, line_range):
    temp_file = tmp_path / "windows.txt"
    temp_file.write_bytes(b"hello\r\nworld\r\n")

    result = await CatTool().execute(
        ToolCall("cat", {"filename": str(temp_file), "line_range": line_range})
    )

    assert result.message == "@@ lines 1-2 @@\nhello\nworld\n@@ end lines 1-2 @@"
