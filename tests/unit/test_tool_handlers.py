import json

import pytest
from unittest.mock import patch, Mock
from mcp.types import TextContent
from mcp_logseq.access import AccessConfig
import mcp_logseq.tools as tools
from mcp_logseq.tools import (
    CreatePageToolHandler,
    ListPagesToolHandler,
    GetPageContentToolHandler,
    DeletePageToolHandler,
    DeleteBlockToolHandler,
    UpdateBlockToolHandler,
    GetBlockToolHandler,
    UpdatePageToolHandler,
    SearchToolHandler,
    QueryToolHandler,
    FindPagesByPropertyToolHandler,
    GetPagesFromNamespaceToolHandler,
    GetPagesTreeFromNamespaceToolHandler,
    RenamePageToolHandler,
    GetPageBacklinksToolHandler,
    InsertNestedBlockToolHandler,
)


class TestToolConfiguration:
    """Settings-driven tool configuration (see tests/unit/test_settings.py
    for the full env-var wiring coverage)."""

    @patch.dict("os.environ", {"LOGSEQ_API_READ_TIMEOUT": "60"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_make_api_passes_configured_timeout(self, mock_logseq_class):
        tools._make_api()

        assert mock_logseq_class.call_args.kwargs["timeout"] == (3, 60.0)

    @patch.dict(
        "os.environ",
        {"LOGSEQ_API_CONNECT_TIMEOUT": "2.5", "LOGSEQ_API_READ_TIMEOUT": "15.0"},
    )
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_make_api_passes_env_timeouts_end_to_end(self, mock_logseq_class):
        tools._make_api()

        assert mock_logseq_class.call_args.kwargs["timeout"] == (2.5, 15.0)


class TestCreatePageToolHandler:
    """Test cases for the new CreatePageToolHandler with block parsing."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = CreatePageToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "create_page"
        assert tool.description is not None
        assert "Create a new page in Logseq" in tool.description
        # New handler only requires title
        assert tool.input_schema["required"] == ["title"]
        # Should have content, properties as optional
        assert "content" in tool.input_schema["properties"]
        assert "properties" in tool.input_schema["properties"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_with_markdown(self, mock_logseq_class):
        """Test successful page creation with markdown content."""
        # Setup mock
        mock_api = Mock()
        mock_api.page_exists.return_value = False
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {"title": "Test Page", "content": "# Heading\n\n- Item 1\n- Item 2"}

        result = handler.run_tool(args)

        # Verify API was called correctly (new method)
        mock_api.create_page_with_blocks.assert_called_once()
        call_args = mock_api.create_page_with_blocks.call_args
        assert call_args[0][0] == "Test Page"  # title
        assert isinstance(call_args[0][1], list)  # blocks

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "Successfully created page 'Test Page'" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_frontmatter(self, mock_logseq_class):
        """Test page creation with YAML frontmatter."""
        mock_api = Mock()
        mock_api.page_exists.return_value = False
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {"title": "Test Page", "content": "---\ntags: [test]\n---\n\n# Content"}

        result = handler.run_tool(args)

        # Verify properties were extracted and passed
        call_args = mock_api.create_page_with_blocks.call_args
        properties = call_args[0][2]  # third argument is properties
        assert properties.get("tags") == ["test"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_explicit_properties(self, mock_logseq_class):
        """Test page creation with explicit properties argument."""
        mock_api = Mock()
        mock_api.page_exists.return_value = False
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {
            "title": "Test Page",
            "content": "Content here",
            "properties": {"priority": "high"},
        }

        result = handler.run_tool(args)

        # Verify properties were passed
        call_args = mock_api.create_page_with_blocks.call_args
        properties = call_args[0][2]
        assert properties.get("priority") == "high"

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_empty_page(self, mock_logseq_class):
        """Test creating empty page (title only)."""
        mock_api = Mock()
        mock_api.page_exists.return_value = False
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {"title": "Empty Page"}

        result = handler.run_tool(args)

        # Should create page with empty blocks
        call_args = mock_api.create_page_with_blocks.call_args
        assert call_args[0][0] == "Empty Page"
        assert call_args[0][1] == []  # empty blocks

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    def test_run_tool_missing_title(self):
        """Test tool with missing title."""
        handler = CreatePageToolHandler()

        with pytest.raises(RuntimeError, match="title argument required"):
            handler.run_tool({"content": "Test"})

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_api_error(self, mock_logseq_class):
        """Test tool with API error."""
        mock_api = Mock()
        mock_api.page_exists.return_value = False
        mock_api.create_page_with_blocks.side_effect = Exception("API Error")
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {"title": "Test Page", "content": "Test content"}

        with pytest.raises(Exception, match="API Error"):
            handler.run_tool(args)

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_existing_page_errors_without_creating(self, mock_logseq_class):
        """create_page must not create a duplicate when the page already exists."""
        mock_api = Mock()
        mock_api.page_exists.return_value = True
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()
        args = {"title": "Existing Page", "content": "# Some content"}

        with pytest.raises(ValueError, match="already exists"):
            handler.run_tool(args)

        mock_api.create_page_with_blocks.assert_not_called()

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_existing_page_error_mentions_update_page(self, mock_logseq_class):
        """The duplicate-page error should point the client at update_page."""
        mock_api = Mock()
        mock_api.page_exists.return_value = True
        mock_logseq_class.return_value = mock_api

        handler = CreatePageToolHandler()

        with pytest.raises(ValueError, match="update_page"):
            handler.run_tool({"title": "Existing Page"})


class TestListPagesToolHandler:
    """Test cases for ListPagesToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = ListPagesToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "list_pages"
        assert tool.description is not None
        assert "Lists all pages in a LogSeq graph" in tool.description
        assert tool.input_schema["required"] == []

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_limit(self, mock_logseq_class):
        mock_api = Mock()
        mock_api.list_pages.return_value = [
            {"originalName": n, "journal?": False} for n in ["C", "A", "B"]
        ]
        mock_logseq_class.return_value = mock_api

        text = ListPagesToolHandler().run_tool({"limit": 2.0})[0].text

        assert "- A\n- B" in text and "- C" not in text
        assert "Showing 2 of 3 pages" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_exclude_journals(self, mock_logseq_class):
        """Test successful page listing excluding journals."""
        # Setup mock
        mock_api = Mock()
        mock_api.list_pages.return_value = [
            {"originalName": "Regular Page", "journal?": False},
            {"originalName": "Journal Page", "journal?": True},
            {"name": "Another Page", "journal?": False},
        ]
        mock_logseq_class.return_value = mock_api

        handler = ListPagesToolHandler()
        result = handler.run_tool({"include_journals": False})

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text

        assert "Regular Page" in text
        assert "Another Page" in text
        assert "Journal Page" not in text
        assert "Total pages: 2" in text
        assert "(excluding journal pages)" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_include_journals(self, mock_logseq_class):
        """Test successful page listing including journals."""
        # Setup mock
        mock_api = Mock()
        mock_api.list_pages.return_value = [
            {"originalName": "Regular Page", "journal?": False},
            {"originalName": "Journal Page", "journal?": True},
        ]
        mock_logseq_class.return_value = mock_api

        handler = ListPagesToolHandler()
        result = handler.run_tool({"include_journals": True})

        # Verify result
        text = result[0].text
        assert "Regular Page" in text
        assert "Journal Page" in text
        assert "Total pages: 2" in text
        assert "(including journal pages)" in text


    # 2026-09-01T00:00:00Z = 1788220800000 ms
    RECENCY_PAGES = [
        {"originalName": "Old", "journal?": False, "updatedAt": 1788220800000 - 86400000},
        {"originalName": "New", "journal?": False, "updatedAt": 1788220800000 + 3600000},
        {"originalName": "Mid", "journal?": False, "updatedAt": 1788220800000},
        {"originalName": "Undated", "journal?": False, "updatedAt": None},
        {"originalName": "Secret", "journal?": False, "updatedAt": 1788220800000 + 7200000,
         "properties": {"tags": ["private"]}},
    ]

    def _run_recency(self, args):
        mock_api = Mock()
        mock_api.list_pages.return_value = self.RECENCY_PAGES
        with patch("mcp_logseq.tools._make_api", return_value=mock_api), \
             patch("mcp_logseq.access.get_access_config",
                   return_value=AccessConfig(exclude_tags=["private"])):
            return ListPagesToolHandler().run_tool(args)[0].text

    def test_sort_updated_most_recent_first_undated_last(self):
        text = self._run_recency({"sort": "updated"})
        assert text.index("- New") < text.index("- Mid") < text.index("- Old") < text.index("- Undated")
        assert "- New (updated 2026-09-01 01:00 UTC)" in text
        assert "- Undated\n" in text  # no timestamp when updatedAt missing
        assert "Secret" not in text  # ACL still applied
        assert "Total pages: 4" in text

    def test_default_sort_is_name_with_timestamps(self):
        text = self._run_recency({})
        assert text.index("- Mid") < text.index("- New") < text.index("- Old") < text.index("- Undated")
        assert "- Old (updated 2026-08-31 00:00 UTC)" in text

    @pytest.mark.parametrize("since", [1788220800000, "1788220800000", "2026-09-01", "2026-09-01T00:00:00", "2026-09-01T03:00:00+03:00"])
    def test_updated_since_ms_and_iso(self, since):
        text = self._run_recency({"updated_since": since})
        assert "- New" in text and "- Mid" in text
        assert "- Old" not in text
        assert "Undated" not in text  # excluded when filter set
        assert "Secret" not in text
        assert "Total pages: 2" in text

    def test_limit_applies_after_sort(self):
        text = self._run_recency({"sort": "updated", "limit": 1})
        assert "- New" in text and "- Mid" not in text
        assert "Showing 1 of 4 pages" in text

    @pytest.mark.parametrize("args", [{"updated_since": "last week"}, {"updated_since": True}])
    def test_invalid_args_raise(self, args):
        with pytest.raises(ValueError, match="Invalid"):
            self._run_recency(args)


class TestGetPageContentToolHandler:
    """Test cases for GetPageContentToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = GetPageContentToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "get_page_content"
        assert tool.description is not None
        assert "Get the content of a specific page" in tool.description
        assert tool.input_schema["required"] == ["page_name"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_text_format(self, mock_logseq_class):
        """Test successful page content retrieval in text format."""
        # Setup mock - properties are in the first block's content (as Logseq returns them)
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {
                "originalName": "Test Page",
                "properties": {"tags": ["test"], "priority": "high"},
            },
            "blocks": [
                {"content": "Block 1 content\ntags:: [[test]]\npriority:: high"},
                {"content": "Block 2 content"},
            ],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "text"})

        # Verify result
        assert len(result) == 1
        text = result[0].text

        # Properties shown in content (no YAML frontmatter duplication)
        assert "Block 1 content" in text
        assert "tags:: [[test]]" in text  # Properties in content
        assert "priority:: high" in text  # Properties in content
        assert "Block 2 content" in text
        # No YAML frontmatter
        assert not text.startswith("---")

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_json_format(self, mock_logseq_class):
        """Test successful page content retrieval in JSON format."""
        # Setup mock
        mock_data = {"page": {"name": "Test"}, "blocks": []}
        mock_api = Mock()
        mock_api.get_page_content.return_value = mock_data
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "json"})

        # Verify result is valid JSON (not Python repr)
        import json
        parsed = json.loads(result[0].text)
        assert parsed == mock_data

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_page_not_found(self, mock_logseq_class):
        """Test page content retrieval for non-existent page."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_page_content.return_value = None
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Non-existent"})

        # Verify result
        assert "Page 'Non-existent' not found" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_nested_blocks_text_format(
        self, mock_logseq_class, mock_logseq_responses
    ):
        """Test page content retrieval with nested blocks (2 levels)."""
        # Setup mock with nested blocks
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {"originalName": "Test Page", "properties": {}},
            "blocks": mock_logseq_responses["get_page_blocks_nested"],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "text"})

        # Verify result
        text = result[0].text
        assert "- DONE Parent task" in text
        assert "  - Child task 1" in text  # Indented with 2 spaces
        assert "  - TODO Child task 2" in text  # Indented with 2 spaces
        assert "    - Grandchild detail" in text  # Indented with 4 spaces

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_deep_nesting_text_format(
        self, mock_logseq_class, mock_logseq_responses
    ):
        """Test page content with deep nesting (3+ levels)."""
        # Setup mock - use the nested data which has 3 levels
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {"originalName": "Test Page", "properties": {}},
            "blocks": mock_logseq_responses["get_page_blocks_nested"],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "text"})

        # Verify all 3 levels appear
        text = result[0].text
        lines = text.split("\n")

        # Find the lines with our content
        parent_line = [l for l in lines if "DONE Parent task" in l][0]
        child_line = [l for l in lines if "TODO Child task 2" in l][0]
        grandchild_line = [l for l in lines if "Grandchild detail" in l][0]

        # Verify indentation levels (count leading spaces before '-')
        assert parent_line.startswith("- DONE Parent task")  # 0 spaces
        assert child_line.startswith("  - TODO Child task 2")  # 2 spaces
        assert grandchild_line.startswith("    - Grandchild detail")  # 4 spaces

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_max_depth_limit(
        self, mock_logseq_class, mock_logseq_responses
    ):
        """Test max_depth parameter limits nesting display."""
        # Setup mock with 3-level nesting
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {"originalName": "Test Page", "properties": {}},
            "blocks": mock_logseq_responses["get_page_blocks_nested"],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        # Set max_depth to 1 (show parent + immediate children only)
        result = handler.run_tool(
            {"page_name": "Test Page", "format": "text", "max_depth": 1}
        )

        text = result[0].text

        # Verify parent and children appear
        assert "- DONE Parent task" in text
        assert "  - Child task 1" in text
        assert "  - TODO Child task 2" in text

        # Verify grandchild does NOT appear
        assert "Grandchild detail" not in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_markers_and_properties(
        self, mock_logseq_class, mock_logseq_responses
    ):
        """Test that markers and properties are preserved in content as returned by Logseq."""
        # Setup mock - properties are already in content (as Logseq returns them)
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {"originalName": "Test Page", "properties": {}},
            "blocks": [
                {
                    "id": "block-1",
                    "content": "DONE Parent task\npriority:: high",  # Properties in content
                    "marker": "DONE",
                    "properties": {"priority": "high"},
                    "children": [
                        {
                            "id": "block-1-1",
                            "content": "Child task 1",
                            "properties": {},
                            "children": [],
                        },
                        {
                            "id": "block-1-2",
                            "content": "TODO Child task 2\ntags:: [[urgent]]",  # Tags in content
                            "marker": "TODO",
                            "properties": {"tags": ["urgent"]},
                            "children": [
                                {
                                    "id": "block-1-2-1",
                                    "content": "Grandchild detail",
                                    "properties": {},
                                    "children": [],
                                }
                            ],
                        },
                    ],
                }
            ],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "text"})

        text = result[0].text

        # Verify markers are preserved in content
        assert "DONE Parent task" in text
        assert "TODO Child task 2" in text

        # Verify properties are shown as they appear in content (no extra formatting)
        assert "priority:: high" in text  # As Logseq stores it in content
        assert "tags:: [[urgent]]" in text  # As Logseq stores tags in content

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_multiple_children_same_level(
        self, mock_logseq_class, mock_logseq_responses
    ):
        """Test that multiple sibling blocks at the same level are formatted correctly."""
        # Setup mock with multiple siblings
        mock_api = Mock()
        mock_api.get_page_content.return_value = {
            "page": {"originalName": "Test Page", "properties": {}},
            "blocks": mock_logseq_responses["get_page_blocks_multiple_siblings"],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetPageContentToolHandler()
        result = handler.run_tool({"page_name": "Test Page", "format": "text"})

        text = result[0].text
        lines = text.split("\n")

        # Find all child lines
        child_lines = [
            l for l in lines if l.strip().startswith("- ") and "child" in l.lower()
        ]

        # Should have parent + 3 children = 4 lines with "child" in them
        assert len(child_lines) >= 4

        # Verify all children have same indentation (2 spaces)
        first_child = [l for l in lines if "First child" in l][0]
        second_child = [l for l in lines if "Second child" in l][0]
        third_child = [l for l in lines if "Third child" in l][0]

        assert first_child.startswith("  - First child")
        assert second_child.startswith("  - Second child")
        assert third_child.startswith("  - Third child")


class TestDeletePageToolHandler:
    """Test cases for DeletePageToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = DeletePageToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "delete_page"
        assert tool.description is not None
        assert "Delete a page from LogSeq" in tool.description
        assert tool.input_schema["required"] == ["page_name"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful page deletion."""
        # Setup mock
        mock_api = Mock()
        mock_api.delete_page.return_value = {"success": True}
        mock_logseq_class.return_value = mock_api

        handler = DeletePageToolHandler()
        result = handler.run_tool({"page_name": "Test Page"})

        # Verify API was called
        mock_api.delete_page.assert_called_once_with("Test Page")

        # Verify result
        text = result[0].text
        assert "✅ Successfully deleted page 'Test Page'" in text
        assert "🗑️  Page 'Test Page' has been permanently removed" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_page_not_found(self, mock_logseq_class):
        """Test deletion of non-existent page."""
        # Setup mock to raise ValueError
        mock_api = Mock()
        mock_api.delete_page.side_effect = ValueError("Page 'Test' does not exist")
        mock_logseq_class.return_value = mock_api

        handler = DeletePageToolHandler()
        result = handler.run_tool({"page_name": "Test"})

        # Verify error handling
        text = result[0].text
        assert "❌ Error: Page 'Test' does not exist" in text


class TestDeleteBlockToolHandler:
    """Test cases for DeleteBlockToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = DeleteBlockToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "delete_block"
        assert "Delete a block from LogSeq" in tool.description
        assert tool.input_schema["required"] == ["block_uuid"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful block deletion returns confirmation with UUID."""
        mock_api = Mock()
        mock_api.delete_block.return_value = None
        mock_logseq_class.return_value = mock_api

        handler = DeleteBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123"})

        mock_api.delete_block.assert_called_once_with("abc-123")
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "✅ Successfully deleted block 'abc-123'" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    def test_run_tool_missing_block_uuid(self):
        """Test that omitting block_uuid raises RuntimeError."""
        handler = DeleteBlockToolHandler()

        with pytest.raises(RuntimeError, match="block_uuid argument required"):
            handler.run_tool({})

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_value_error_returns_error_message(self, mock_logseq_class):
        """Test that a ValueError from the API returns an error TextContent."""
        mock_api = Mock()
        mock_api.delete_block.side_effect = ValueError("Block 'abc-123' does not exist")
        mock_logseq_class.return_value = mock_api

        handler = DeleteBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "❌ Error: Block 'abc-123' does not exist" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_generic_exception_returns_failed_message(
        self, mock_logseq_class, caplog
    ):
        """Test that a generic exception returns a failed TextContent and logs the error."""
        import logging

        mock_api = Mock()
        mock_api.delete_block.side_effect = Exception("Unexpected API failure")
        mock_logseq_class.return_value = mock_api

        handler = DeleteBlockToolHandler()

        with caplog.at_level(logging.ERROR, logger="mcp-logseq"):
            result = handler.run_tool({"block_uuid": "abc-123"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "❌ Failed to delete block 'abc-123'" in result[0].text
        assert "Unexpected API failure" in result[0].text
        assert "Failed to delete block" in caplog.text


class TestUpdateBlockToolHandler:
    """Test cases for UpdateBlockToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = UpdateBlockToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "update_block"
        assert "Update the content of an existing LogSeq block" in tool.description
        assert tool.input_schema["required"] == ["block_uuid", "content"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful block update returns confirmation with UUID."""
        mock_api = Mock()
        mock_api.update_block.return_value = None
        mock_logseq_class.return_value = mock_api

        handler = UpdateBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123", "content": "Updated text"})

        mock_api.update_block.assert_called_once_with("abc-123", "Updated text")
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "✅ Successfully updated block 'abc-123'" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    def test_run_tool_missing_args(self):
        """Test that omitting required args raises RuntimeError."""
        handler = UpdateBlockToolHandler()

        with pytest.raises(RuntimeError, match="block_uuid and content arguments required"):
            handler.run_tool({"block_uuid": "abc-123"})

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_value_error_returns_error_message(self, mock_logseq_class):
        """Test that a ValueError from the API returns an error TextContent."""
        mock_api = Mock()
        mock_api.update_block.side_effect = ValueError("Block 'abc-123' does not exist")
        mock_logseq_class.return_value = mock_api

        handler = UpdateBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123", "content": "Updated text"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "❌ Error: Block 'abc-123' does not exist" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_generic_exception_returns_failed_message(
        self, mock_logseq_class, caplog
    ):
        """Test that a generic exception returns a failed TextContent and logs the error."""
        import logging

        mock_api = Mock()
        mock_api.update_block.side_effect = Exception("Unexpected API failure")
        mock_logseq_class.return_value = mock_api

        handler = UpdateBlockToolHandler()

        with caplog.at_level(logging.ERROR, logger="mcp-logseq"):
            result = handler.run_tool({"block_uuid": "abc-123", "content": "Updated text"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "❌ Failed to update block 'abc-123'" in result[0].text
        assert "Unexpected API failure" in result[0].text
        assert "Failed to update block" in caplog.text


class TestUpdatePageToolHandler:
    """Test cases for the new UpdatePageToolHandler with block parsing."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = UpdatePageToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "update_page"
        assert tool.description is not None
        assert "Update a page in Logseq" in tool.description
        assert tool.input_schema["required"] == ["page_name"]
        # Should have mode parameter
        assert "mode" in tool.input_schema["properties"]
        assert tool.input_schema["properties"]["mode"]["enum"] == ["append", "replace"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_append_mode(self, mock_logseq_class):
        """Test page update in append mode (default)."""
        mock_api = Mock()
        mock_api.update_page_with_blocks.return_value = {
            "updates": [("blocks_appended", 2)],
            "page": "Test Page",
        }
        mock_logseq_class.return_value = mock_api

        handler = UpdatePageToolHandler()
        result = handler.run_tool(
            {"page_name": "Test Page", "content": "# New Content\n\n- Item 1"}
        )

        # Verify API was called with append mode
        call_args = mock_api.update_page_with_blocks.call_args
        assert call_args[1]["mode"] == "append"

        # Verify result
        text = result[0].text
        assert "Successfully updated page 'Test Page'" in text
        assert "Mode: append" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_replace_mode(self, mock_logseq_class):
        """Test page update in replace mode."""
        mock_api = Mock()
        mock_api.update_page_with_blocks.return_value = {
            "updates": [("cleared", True), ("blocks_replaced", 3)],
            "page": "Test Page",
        }
        mock_logseq_class.return_value = mock_api

        handler = UpdatePageToolHandler()
        result = handler.run_tool(
            {
                "page_name": "Test Page",
                "content": "# Replaced Content",
                "mode": "replace",
            }
        )

        # Verify API was called with replace mode
        call_args = mock_api.update_page_with_blocks.call_args
        assert call_args[1]["mode"] == "replace"

        # Verify result mentions clearing
        text = result[0].text
        assert "Mode: replace" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_properties(self, mock_logseq_class):
        """Test page update with properties."""
        mock_api = Mock()
        mock_api.update_page_with_blocks.return_value = {
            "updates": [("properties", {"priority": "high"})],
            "page": "Test Page",
        }
        mock_logseq_class.return_value = mock_api

        handler = UpdatePageToolHandler()
        result = handler.run_tool(
            {"page_name": "Test Page", "properties": {"priority": "high"}}
        )

        # Verify properties were passed
        call_args = mock_api.update_page_with_blocks.call_args
        assert call_args[0][2] == {"priority": "high"}

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    def test_run_tool_no_updates(self):
        """Test update with no content or properties."""
        handler = UpdatePageToolHandler()
        result = handler.run_tool({"page_name": "Test Page"})

        # Verify error handling
        text = result[0].text
        assert "Error: Either 'content' or 'properties' must be provided" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_page_not_found(self, mock_logseq_class):
        """Test update on non-existent page."""
        mock_api = Mock()
        mock_api.update_page_with_blocks.side_effect = ValueError(
            "Page 'Test' does not exist"
        )
        mock_logseq_class.return_value = mock_api

        handler = UpdatePageToolHandler()
        result = handler.run_tool({"page_name": "Test", "content": "New content"})

        text = result[0].text
        assert "Error: Page 'Test' does not exist" in text


class TestSearchToolHandler:
    """Test cases for SearchToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = SearchToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "search"
        assert tool.description is not None
        assert "Search for content across LogSeq pages" in tool.description
        assert tool.input_schema["required"] == ["query"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful search."""
        # Setup mock
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [{"block/content": "Found content"}],
            "pages": ["Matching Page"],
            "pages-content": [{"block/snippet": "Snippet content"}],
            "files": [],
            "has-more?": False,
        }
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        result = handler.run_tool({"query": "test"})

        # Verify API was called
        mock_api.search_content.assert_called_once_with("test", {"limit": 20})

        # Verify result (markdown-mode formatting, _db_mode defaults to False)
        text = result[0].text
        assert "# Search Results for 'test'" in text
        assert "Content Blocks (1 found)" in text
        assert "Found content" in text
        assert "Matching Pages (1 found)" in text
        assert "Matching Page" in text
        assert "Total results found: 3" in text  # blocks(1) + snippets(1) + pages(1)

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_no_results(self, mock_logseq_class):
        """Test search with no results."""
        # Setup mock
        mock_api = Mock()
        mock_api.search_content.return_value = None
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        result = handler.run_tool({"query": "nothing"})

        # Verify result
        text = result[0].text
        assert "No search results found for 'nothing'" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_with_options(self, mock_logseq_class):
        """Test search with custom options."""
        # Setup mock
        mock_api = Mock()
        mock_api.search_content.return_value = {"blocks": [], "pages": [], "files": []}
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        result = handler.run_tool(
            {
                "query": "test",
                "limit": 5,
                "include_blocks": False,
                "include_files": True,
            }
        )

        # Verify API was called with correct options
        mock_api.search_content.assert_called_once_with("test", {"limit": 5})

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_db_mode(self, mock_logseq_class):
        """Test search with DB-mode response format."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [
                {"page?": True, "fullTitle": "Claude Code sessie", "uuid": "page-uuid",
                 "content": "Claude Code sessie", "page": "page-uuid"},
                {"page?": False, "content": "[[Claude Code sessie]]", "uuid": "block-uuid",
                 "page": "00000001-2026-0323-0000-000000000000"},
            ],
            "hasMore?": False,
        }
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        with patch("mcp_logseq.tools._get_db_mode", return_value=True):
            result = handler.run_tool({"query": "Claude Code sessie"})

        text = result[0].text
        assert "Matching Pages (1 found)" in text
        assert "Claude Code sessie" in text
        assert "Content Blocks (1 found)" in text
        assert "block-uuid" in text
        assert "Total results found: 2" in text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_json_format_markdown_mode(self, mock_logseq_class):
        """Test JSON format preserves block UUIDs in markdown mode."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [
                {"block/content": "TODO task one", "block/uuid": "uuid-1", "block/page": 42},
            ],
            "pages": ["Project Page"],
            "pages-content": [{"block/snippet": "Snippet content"}],
            "files": [],
            "has-more?": False,
        }
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        result = handler.run_tool({"query": "TODO", "format": "json"})

        data = json.loads(result[0].text)
        assert data["query"] == "TODO"
        assert data["mode"] == "markdown"
        assert data["blocks"][0]["block/uuid"] == "uuid-1"
        assert data["pages"] == ["Project Page"]
        assert data["pages_content"][0]["block/snippet"] == "Snippet content"
        assert data["has_more"] is False

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_json_format_db_mode(self, mock_logseq_class):
        """Test JSON format preserves UUIDs and page refs in DB mode."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [
                {"page?": True, "fullTitle": "Some Page", "uuid": "page-uuid",
                 "content": "Some Page", "page": "page-uuid"},
                {"page?": False, "content": "$pfts_2lqh>$match$<pfts_2lqh$ text",
                 "uuid": "block-uuid", "page": "parent-page-uuid"},
            ],
            "hasMore?": True,
        }
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        with patch("mcp_logseq.tools._get_db_mode", return_value=True):
            result = handler.run_tool({"query": "match", "format": "json"})

        data = json.loads(result[0].text)
        assert data["mode"] == "db"
        assert data["pages"][0]["uuid"] == "page-uuid"
        assert data["blocks"][0]["uuid"] == "block-uuid"
        assert data["blocks"][0]["page"] == "parent-page-uuid"
        assert data["blocks"][0]["content"] == "match text"
        assert data["has_more"] is True

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_json_format_respects_exclusions(self, mock_logseq_class):
        """Test JSON format filters excluded pages and hides snippets."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [],
            "pages": ["Secret Page", "Public Page"],
            "pages-content": [{"block/snippet": "secret snippet"}],
            "files": [],
            "has-more?": False,
        }
        mock_api.list_pages.return_value = [
            {"originalName": "Secret Page", "properties": {"tags": ["private"]}},
        ]
        mock_logseq_class.return_value = mock_api

        handler = SearchToolHandler()
        with patch("mcp_logseq.access.get_access_config", return_value=AccessConfig(exclude_tags=["private"])):
            result = handler.run_tool({"query": "secret", "format": "json"})

        data = json.loads(result[0].text)
        assert data["pages"] == ["Public Page"]
        assert "pages_content" not in data


    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_db_mode_hides_unnamed_pages_when_exclusions_active(self, mock_logseq_class):
        """DB-mode page results without fullTitle/title fail closed under exclusions (#57)."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [
                {"page?": True, "fullTitle": "Public Page", "uuid": "u1", "content": "Public Page"},
                {"page?": True, "fullTitle": "Secret Page", "uuid": "u2", "content": "Secret Page"},
                {"page?": True, "uuid": "u3", "content": "some unrelated text"},
            ],
            "hasMore?": False,
        }
        mock_api.list_pages.return_value = [
            {"originalName": "Secret Page", "properties": {"tags": ["private"]}},
        ]
        mock_logseq_class.return_value = mock_api
        handler = SearchToolHandler()

        with patch("mcp_logseq.tools._get_db_mode", return_value=True), \
             patch("mcp_logseq.access.get_access_config", return_value=AccessConfig(exclude_tags=["private"])):
            text = handler.run_tool({"query": "page"})[0].text
            data = json.loads(handler.run_tool({"query": "page", "format": "json"})[0].text)

        assert "Matching Pages (1 found)" in text
        assert "Public Page" in text
        assert "Secret Page" not in text
        assert "unrelated" not in text
        assert [p["uuid"] for p in data["pages"]] == ["u1"]


    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_db_mode_exclusions_hide_counts_files_and_has_more(self, mock_logseq_class):
        """Raw counts, file paths and hasMore? must not reveal excluded matches."""
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [
                {"page?": True, "fullTitle": "Secret Page", "uuid": "u2", "content": "Secret Page"},
                {"page?": False, "content": "secret block", "uuid": "b1", "page": "secret-uuid"},
            ],
            "files": ["pages/Secret Page.md"],
            "hasMore?": True,
        }
        mock_api.resolve_page_uuids.return_value = {"secret-uuid": "Secret Page"}
        mock_api.list_pages.return_value = [
            {"originalName": "Secret Page", "properties": {"tags": ["private"]}},
        ]
        mock_logseq_class.return_value = mock_api
        handler = SearchToolHandler()

        with patch("mcp_logseq.tools._get_db_mode", return_value=True), \
             patch("mcp_logseq.access.get_access_config", return_value=AccessConfig(exclude_tags=["private"])):
            text = handler.run_tool({"query": "secret"})[0].text
            data = json.loads(handler.run_tool({"query": "secret", "format": "json"})[0].text)

        assert "Total results found: 0" in text
        assert "Secret Page" not in text
        assert "More results available" not in text
        assert data["pages"] == [] and data["blocks"] == [] and data.get("files", []) == []
        assert data["has_more"] is False

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_markdown_mode_exclusions_hide_counts_files_and_has_more(self, mock_logseq_class):
        mock_api = Mock()
        mock_api.search_content.return_value = {
            "blocks": [{"block/content": "secret block", "block/uuid": "b1", "block/page": 1}],
            "pages": ["Secret Page", "Public Page"],
            "pages-content": [{"block/snippet": "secret snippet"}],
            "files": ["pages/Secret Page.md"],
            "has-more?": True,
        }
        mock_api.list_pages.return_value = [
            {"originalName": "Secret Page", "properties": {"tags": ["private"]}},
        ]
        mock_logseq_class.return_value = mock_api
        handler = SearchToolHandler()

        with patch("mcp_logseq.access.get_access_config", return_value=AccessConfig(exclude_tags=["private"])):
            text = handler.run_tool({"query": "secret"})[0].text
            data = json.loads(handler.run_tool({"query": "secret", "format": "json"})[0].text)

        assert "Total results found: 1" in text  # only "Public Page"
        assert "Secret Page" not in text
        assert "More results available" not in text
        assert data["pages"] == ["Public Page"] and data.get("files", []) == []
        assert data["has_more"] is False


class TestQueryToolHandler:
    """Test cases for QueryToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = QueryToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "query"
        assert "Execute a Logseq DSL query" in tool.description
        assert "query" in tool.input_schema["properties"]
        assert "limit" in tool.input_schema["properties"]
        assert "result_type" in tool.input_schema["properties"]
        assert tool.input_schema["required"] == ["query"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful DSL query."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Customer/Orienteme", "propertiesTextValues": {"type": "customer"}},
            {"originalName": "Customer/InsideOut", "propertiesTextValues": {"type": "customer"}}
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(page-property type customer)"})

        mock_api.query_dsl.assert_called_once_with("(page-property type customer)")

        text = result[0].text
        assert "# Query Results" in text
        assert "(page-property type customer)" in text
        assert "Customer/Orienteme" in text
        assert "Customer/InsideOut" in text
        assert "Total: 2 results" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_empty_results(self, mock_logseq_class):
        """Test query with no results."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(page-property nonexistent)"})

        text = result[0].text
        assert "No results found for query" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_with_limit(self, mock_logseq_class):
        """Test query with limit parameter."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": f"Page{i}"} for i in range(10)
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(page-property type)", "limit": 3})

        text = result[0].text
        assert "Page0" in text
        assert "Page2" in text
        assert "Showing 3 of 10 results" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_result_type_pages_only(self, mock_logseq_class):
        """Test query filtered to pages only."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Customer/Test"},
            {"content": "Block content"}
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(page-property type)", "result_type": "pages_only"})

        text = result[0].text
        assert "Customer/Test" in text
        assert "Block content" not in text
        assert "Total: 1 results" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_result_type_blocks_only(self, mock_logseq_class):
        """Test query filtered to blocks only."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Customer/Test"},
            {"content": "Block content"}
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(task todo)", "result_type": "blocks_only"})

        text = result[0].text
        assert "Customer/Test" not in text
        assert "Block content" in text
        assert "Total: 1 results" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_invalid_query(self, mock_logseq_class):
        """Test error handling for invalid query."""
        mock_api = Mock()
        mock_api.query_dsl.side_effect = Exception("Invalid query syntax")
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(invalid"})

        text = result[0].text
        assert "Query failed" in text
        assert "Invalid query syntax" in text
        assert "https://docs.logseq.com" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test missing required argument."""
        handler = QueryToolHandler()

        with pytest.raises(RuntimeError, match="query argument required"):
            handler.run_tool({})

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_json_format(self, mock_logseq_class):
        """Test JSON format returns raw items with UUIDs and page info."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"content": "TODO write docs", "uuid": "block-uuid-1",
             "page": {"id": 7, "name": "project", "originalName": "Project"}},
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({"query": "(task TODO)", "format": "json"})

        data = json.loads(result[0].text)
        assert data["query"] == "(task TODO)"
        assert data["total"] == 1
        assert data["results"][0]["uuid"] == "block-uuid-1"
        assert data["results"][0]["page"]["originalName"] == "Project"

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_json_format_applies_limit_and_filters(self, mock_logseq_class):
        """Test JSON format respects limit and result_type filtering."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Page A"},
            {"content": "Block one", "uuid": "u1"},
            {"content": "Block two", "uuid": "u2"},
        ]
        mock_logseq_class.return_value = mock_api

        handler = QueryToolHandler()
        result = handler.run_tool({
            "query": "(task TODO)", "format": "json",
            "result_type": "blocks_only", "limit": 1,
        })

        data = json.loads(result[0].text)
        assert data["total"] == 2
        assert len(data["results"]) == 1
        assert data["results"][0]["uuid"] == "u1"


    @pytest.mark.parametrize("fmt", ["text", "json"])
    def test_run_tool_logseq_error_sentinel(self, fmt):
        """Logseq answers raw datalog with ["error"]; report failure, not a result."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = ["error"]
        with patch("mcp_logseq.tools._make_api", return_value=mock_api):
            text = QueryToolHandler().run_tool(
                {"query": "[:find ?p :where [?p :block/name]]", "format": fmt}
            )[0].text
        assert "Query failed" in text
        assert "rejected" in text
        assert "not supported" in text
        assert '"results"' not in text


class TestFindPagesByPropertyToolHandler:
    """Test cases for FindPagesByPropertyToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = FindPagesByPropertyToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "find_pages_by_property"
        assert "Find all pages that have a specific property" in tool.description
        assert "property_name" in tool.input_schema["properties"]
        assert "property_value" in tool.input_schema["properties"]
        assert "limit" in tool.input_schema["properties"]
        assert tool.input_schema["required"] == ["property_name"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_with_value(self, mock_logseq_class):
        """Test property search with specific value."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Customer/Orienteme", "propertiesTextValues": {"type": "customer"}}
        ]
        mock_logseq_class.return_value = mock_api

        handler = FindPagesByPropertyToolHandler()
        result = handler.run_tool({"property_name": "type", "property_value": "customer"})

        mock_api.query_dsl.assert_called_once_with('(page-property type "customer")')

        text = result[0].text
        assert "Pages with 'type = customer'" in text
        assert "Customer/Orienteme" in text
        assert "Total: 1 pages" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_without_value(self, mock_logseq_class):
        """Test property search without specific value."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": "Customer/Orienteme", "propertiesTextValues": {"type": "customer"}},
            {"originalName": "Projects/Website", "propertiesTextValues": {"type": "project"}}
        ]
        mock_logseq_class.return_value = mock_api

        handler = FindPagesByPropertyToolHandler()
        result = handler.run_tool({"property_name": "type"})

        mock_api.query_dsl.assert_called_once_with('(page-property type)')

        text = result[0].text
        assert "Pages with property 'type'" in text
        assert "Customer/Orienteme" in text
        assert "type: customer" in text
        assert "Projects/Website" in text
        assert "type: project" in text
        assert "Total: 2 pages" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_empty_results(self, mock_logseq_class):
        """Test property search with no results."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = FindPagesByPropertyToolHandler()
        result = handler.run_tool({"property_name": "nonexistent"})

        text = result[0].text
        assert "No pages found with property 'nonexistent'" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_with_limit(self, mock_logseq_class):
        """Test property search with limit."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = [
            {"originalName": f"Page{i}"} for i in range(10)
        ]
        mock_logseq_class.return_value = mock_api

        handler = FindPagesByPropertyToolHandler()
        result = handler.run_tool({"property_name": "type", "limit": 3})

        text = result[0].text
        assert "Page0" in text
        assert "Page2" in text
        assert "Showing 3 of 10 pages" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_escapes_quotes(self, mock_logseq_class):
        """Test that quotes in property values are escaped."""
        mock_api = Mock()
        mock_api.query_dsl.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = FindPagesByPropertyToolHandler()
        handler.run_tool({"property_name": "status", "property_value": 'in "progress"'})

        mock_api.query_dsl.assert_called_once_with('(page-property status "in \\"progress\\"")')

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test missing required argument."""
        handler = FindPagesByPropertyToolHandler()

        with pytest.raises(RuntimeError, match="property_name argument required"):
            handler.run_tool({})
class TestGetPagesFromNamespaceToolHandler:
    """Test cases for GetPagesFromNamespaceToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = GetPagesFromNamespaceToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "get_pages_from_namespace"
        assert "namespace" in tool.description.lower()
        assert "namespace" in tool.input_schema["properties"]
        assert "namespace" in tool.input_schema["required"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful namespace pages retrieval."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_pages_from_namespace.return_value = [
            {"originalName": "Customer/InsideOut"},
            {"originalName": "Customer/Orienteme"}
        ]
        mock_logseq_class.return_value = mock_api

        handler = GetPagesFromNamespaceToolHandler()
        result = handler.run_tool({"namespace": "Customer"})

        # Verify API was called correctly
        mock_api.get_pages_from_namespace.assert_called_once_with("Customer")

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        assert "Customer/InsideOut" in text
        assert "Customer/Orienteme" in text
        assert "Total: 2 pages" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_empty_namespace(self, mock_logseq_class):
        """Test namespace with no pages."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_pages_from_namespace.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = GetPagesFromNamespaceToolHandler()
        result = handler.run_tool({"namespace": "EmptyNamespace"})

        # Verify result
        text = result[0].text
        assert "No pages found in namespace 'EmptyNamespace'" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test tool with missing namespace argument."""
        handler = GetPagesFromNamespaceToolHandler()

        with pytest.raises(RuntimeError, match="namespace argument required"):
            handler.run_tool({})


class TestGetPagesTreeFromNamespaceToolHandler:
    """Test cases for GetPagesTreeFromNamespaceToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = GetPagesTreeFromNamespaceToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "get_pages_tree_from_namespace"
        assert "tree" in tool.description.lower()
        assert "namespace" in tool.input_schema["properties"]
        assert "namespace" in tool.input_schema["required"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful namespace tree retrieval."""
        # Setup mock with hierarchical data
        mock_api = Mock()
        mock_api.get_pages_tree_from_namespace.return_value = [
            {
                "originalName": "Projects/2024",
                "children": [
                    {"originalName": "Projects/2024/ClientA", "children": []},
                    {"originalName": "Projects/2024/ClientB", "children": []}
                ]
            },
            {
                "originalName": "Projects/Archive",
                "children": []
            }
        ]
        mock_logseq_class.return_value = mock_api

        handler = GetPagesTreeFromNamespaceToolHandler()
        result = handler.run_tool({"namespace": "Projects"})

        # Verify API was called correctly
        mock_api.get_pages_tree_from_namespace.assert_called_once_with("Projects")

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        assert "Projects/2024" in text
        assert "Projects/2024/ClientA" in text
        assert "Projects/2024/ClientB" in text
        assert "Projects/Archive" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_empty_namespace(self, mock_logseq_class):
        """Test namespace tree with no pages."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_pages_tree_from_namespace.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = GetPagesTreeFromNamespaceToolHandler()
        result = handler.run_tool({"namespace": "EmptyNamespace"})

        # Verify result
        text = result[0].text
        assert "No pages found in namespace 'EmptyNamespace'" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test tool with missing namespace argument."""
        handler = GetPagesTreeFromNamespaceToolHandler()

        with pytest.raises(RuntimeError, match="namespace argument required"):
            handler.run_tool({})


class TestRenamePageToolHandler:
    """Test cases for RenamePageToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = RenamePageToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "rename_page"
        assert "rename" in tool.description.lower()
        assert "old_name" in tool.input_schema["properties"]
        assert "new_name" in tool.input_schema["properties"]
        assert "old_name" in tool.input_schema["required"]
        assert "new_name" in tool.input_schema["required"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful page rename."""
        # Setup mock
        mock_api = Mock()
        mock_api.rename_page.return_value = None
        mock_logseq_class.return_value = mock_api

        handler = RenamePageToolHandler()
        result = handler.run_tool({"old_name": "OldPage", "new_name": "NewPage"})

        # Verify API was called correctly
        mock_api.rename_page.assert_called_once_with("OldPage", "NewPage")

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        assert "Successfully renamed" in text
        assert "OldPage" in text
        assert "NewPage" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_source_not_found(self, mock_logseq_class):
        """Test rename with non-existent source page."""
        # Setup mock to raise ValueError
        mock_api = Mock()
        mock_api.rename_page.side_effect = ValueError("Page 'NonExistent' does not exist")
        mock_logseq_class.return_value = mock_api

        handler = RenamePageToolHandler()
        result = handler.run_tool({"old_name": "NonExistent", "new_name": "NewPage"})

        # Verify error message
        text = result[0].text
        assert "does not exist" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_target_exists(self, mock_logseq_class):
        """Test rename to existing page name."""
        # Setup mock to raise ValueError
        mock_api = Mock()
        mock_api.rename_page.side_effect = ValueError("Page 'ExistingPage' already exists")
        mock_logseq_class.return_value = mock_api

        handler = RenamePageToolHandler()
        result = handler.run_tool({"old_name": "OldPage", "new_name": "ExistingPage"})

        # Verify error message
        text = result[0].text
        assert "already exists" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test tool with missing arguments."""
        handler = RenamePageToolHandler()

        with pytest.raises(RuntimeError, match="old_name and new_name arguments required"):
            handler.run_tool({"old_name": "OnlyOld"})


class TestGetPageBacklinksToolHandler:
    """Test cases for GetPageBacklinksToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = GetPageBacklinksToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "get_page_backlinks"
        assert "backlink" in tool.description.lower()
        assert "page_name" in tool.input_schema["properties"]
        assert "include_content" in tool.input_schema["properties"]
        assert "page_name" in tool.input_schema["required"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_success(self, mock_logseq_class):
        """Test successful backlinks retrieval."""
        # Setup mock with backlinks data
        mock_api = Mock()
        mock_api.get_page_linked_references.return_value = [
            [
                {"originalName": "Dec 15th, 2024"},
                [
                    {"content": "session [[Customer/Orienteme]]"},
                    {"content": "followup with [[Customer/Orienteme]] team"}
                ]
            ],
            [
                {"originalName": "Projects/AI Consulting"},
                [
                    {"content": "Active client: [[Customer/Orienteme]]"}
                ]
            ]
        ]
        mock_logseq_class.return_value = mock_api

        handler = GetPageBacklinksToolHandler()
        result = handler.run_tool({"page_name": "Customer/Orienteme"})

        # Verify API was called correctly
        mock_api.get_page_linked_references.assert_called_once_with("Customer/Orienteme")

        # Verify result
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        assert "Dec 15th, 2024" in text
        assert "Projects/AI Consulting" in text
        assert "2 references" in text
        assert "1 reference" in text
        assert "Total: 2 pages, 3 references" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_no_backlinks(self, mock_logseq_class):
        """Test page with no backlinks."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_page_linked_references.return_value = []
        mock_logseq_class.return_value = mock_api

        handler = GetPageBacklinksToolHandler()
        result = handler.run_tool({"page_name": "OrphanPage"})

        # Verify result
        text = result[0].text
        assert "No backlinks found for page 'OrphanPage'" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_without_content(self, mock_logseq_class):
        """Test backlinks without including block content."""
        # Setup mock
        mock_api = Mock()
        mock_api.get_page_linked_references.return_value = [
            [
                {"originalName": "Source Page"},
                [{"content": "Reference to [[Target]]"}]
            ]
        ]
        mock_logseq_class.return_value = mock_api

        handler = GetPageBacklinksToolHandler()
        result = handler.run_tool({"page_name": "Target", "include_content": False})

        # Verify result shows page but not detailed content
        text = result[0].text
        assert "Source Page" in text
        assert "1 reference" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_none_page_entity_no_crash(self, mock_logseq_class):
        """Regression test for #45: None page_info in DB-mode results must not crash.

        Logseq DB mode can return [None, [blocks]] as an item in the linked
        references list.  The handler must silently skip such items and still
        return results for valid items.
        """
        mock_api = Mock()
        mock_api.get_page_linked_references.return_value = [
            # DB-mode can produce a None where the page entity should be
            [None, [{"content": "orphan block content"}]],
            # A valid item that must still appear in the output
            [
                {"originalName": "ValidPage"},
                [{"content": "Valid reference content"}],
            ],
        ]
        mock_logseq_class.return_value = mock_api

        handler = GetPageBacklinksToolHandler()
        # Must not raise AttributeError / TypeError
        result = handler.run_tool({"page_name": "TargetPage"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        # Valid item must be present
        assert "ValidPage" in text
        # None item must be silently skipped (no traceback, no crash)

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test tool with missing page_name argument."""
        handler = GetPageBacklinksToolHandler()

        with pytest.raises(RuntimeError, match="page_name argument required"):
            handler.run_tool({})


class TestInsertNestedBlockToolHandler:
    """Test cases for InsertNestedBlockToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = InsertNestedBlockToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "insert_nested_block"
        assert "child" in tool.description.lower() or "nested" in tool.description.lower()
        assert "parent_block_uuid" in tool.input_schema["properties"]
        assert "content" in tool.input_schema["properties"]
        assert "sibling" in tool.input_schema["properties"]
        assert tool.input_schema["required"] == ["parent_block_uuid", "content"]

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_insert_child_success(self, mock_logseq_class):
        """Test successful child block insertion."""
        mock_api = Mock()
        mock_api.insert_block_as_child.return_value = {
            "uuid": "new-block-uuid",
            "content": "Child block content"
        }
        mock_logseq_class.return_value = mock_api

        handler = InsertNestedBlockToolHandler()
        result = handler.run_tool({
            "parent_block_uuid": "parent-uuid",
            "content": "Child block content"
        })

        mock_api.insert_block_as_child.assert_called_once_with(
            parent_block_uuid="parent-uuid",
            content="Child block content",
            properties=None,
            sibling=False
        )
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        text = result[0].text
        assert "✅" in text
        assert "child" in text
        assert "new-block-uuid" in text
        assert "parent-uuid" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_insert_sibling_success(self, mock_logseq_class):
        """Test successful sibling block insertion."""
        mock_api = Mock()
        mock_api.insert_block_as_child.return_value = {
            "uuid": "sibling-block-uuid",
            "content": "Sibling content"
        }
        mock_logseq_class.return_value = mock_api

        handler = InsertNestedBlockToolHandler()
        result = handler.run_tool({
            "parent_block_uuid": "ref-uuid",
            "content": "Sibling content",
            "sibling": True
        })

        mock_api.insert_block_as_child.assert_called_once_with(
            parent_block_uuid="ref-uuid",
            content="Sibling content",
            properties=None,
            sibling=True
        )
        text = result[0].text
        assert "✅" in text
        assert "sibling" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_with_properties(self, mock_logseq_class):
        """Test block insertion with properties."""
        mock_api = Mock()
        mock_api.insert_block_as_child.return_value = {"uuid": "todo-uuid"}
        mock_logseq_class.return_value = mock_api

        handler = InsertNestedBlockToolHandler()
        result = handler.run_tool({
            "parent_block_uuid": "parent-uuid",
            "content": "Do something",
            "properties": {"marker": "TODO"}
        })

        mock_api.insert_block_as_child.assert_called_once_with(
            parent_block_uuid="parent-uuid",
            content="Do something",
            properties={"marker": "TODO"},
            sibling=False
        )
        assert "✅" in result[0].text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    @patch('mcp_logseq.tools.logseq.LogSeq')
    def test_run_tool_api_error(self, mock_logseq_class):
        """Test API failure returns error message."""
        mock_api = Mock()
        mock_api.insert_block_as_child.side_effect = Exception("Block not found")
        mock_logseq_class.return_value = mock_api

        handler = InsertNestedBlockToolHandler()
        result = handler.run_tool({
            "parent_block_uuid": "bad-uuid",
            "content": "Content"
        })

        text = result[0].text
        assert "❌" in text
        assert "Block not found" in text

    @patch.dict('os.environ', {'LOGSEQ_API_TOKEN': 'test_token'})
    def test_run_tool_missing_args(self):
        """Test tool with missing required arguments."""
        handler = InsertNestedBlockToolHandler()

        with pytest.raises(RuntimeError, match="parent_block_uuid and content arguments required"):
            handler.run_tool({"parent_block_uuid": "uuid"})


class TestGetBlockToolHandler:
    """Test cases for GetBlockToolHandler."""

    def test_get_tool_description(self):
        """Test tool description schema."""
        handler = GetBlockToolHandler()
        tool = handler.get_tool_description()

        assert tool.name == "get_block"
        assert "Get a single block" in tool.description
        assert tool.input_schema["required"] == ["block_uuid"]
        assert "include_children" in tool.input_schema["properties"]
        assert "format" in tool.input_schema["properties"]

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_text_format(self, mock_logseq_class):
        """Test successful block retrieval in text format."""
        mock_api = Mock()
        mock_api.get_block.return_value = {
            "uuid": "abc-123",
            "content": "Parent block content",
            "properties": {},
            "children": [
                {
                    "uuid": "child-1",
                    "content": "Child block 1",
                    "properties": {},
                    "children": [],
                }
            ],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123"})

        mock_api.get_block.assert_called_once_with("abc-123", include_children=True)
        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "Parent block content" in result[0].text
        assert "Child block 1" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_success_json_format(self, mock_logseq_class):
        """Test successful block retrieval in JSON format."""
        block_data = {
            "uuid": "abc-123",
            "content": "Block content",
            "properties": {"priority": "high"},
            "children": [],
        }
        mock_api = Mock()
        mock_api.get_block.return_value = block_data
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123", "format": "json"})

        assert len(result) == 1
        import json
        parsed = json.loads(result[0].text)
        assert parsed["uuid"] == "abc-123"
        assert parsed["properties"]["priority"] == "high"

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_without_children(self, mock_logseq_class):
        """Test block retrieval with include_children=false."""
        mock_api = Mock()
        mock_api.get_block.return_value = {
            "uuid": "abc-123",
            "content": "Leaf block",
            "properties": {},
            "children": [],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()
        result = handler.run_tool({"block_uuid": "abc-123", "include_children": False})

        mock_api.get_block.assert_called_once_with("abc-123", include_children=False)
        assert "Leaf block" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_without_children_uuid_refs(self, mock_logseq_class):
        """include_children=false: Logseq returns children as ["uuid", ...] refs.

        The text formatter must render the block itself and skip the refs
        rather than failing with "'list' object has no attribute 'get'".
        """
        mock_api = Mock()
        mock_api.get_block.return_value = {
            "id": 45939,
            "uuid": "6a371a6b-1676-4385-afda-43468c45bc48",
            "content": "## Status",
            "properties": {"heading": 2},
            "format": "markdown",
            "parent": {"id": 21073},
            "page": {"id": 21073},
            "children": [
                ["uuid", "6a371a6b-9c58-4544-8d2b-eefbf4e77137"],
                ["uuid", "6b1314e0-5fb4-499c-aeca-ad7ea4f6ba5e"],
            ],
        }
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()
        result = handler.run_tool({
            "block_uuid": "6a371a6b-1676-4385-afda-43468c45bc48",
            "include_children": False,
        })

        assert len(result) == 1
        assert result[0].text == "- ## Status"
        assert "Failed to get block" not in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    def test_run_tool_missing_block_uuid(self):
        """Test that omitting block_uuid raises RuntimeError."""
        handler = GetBlockToolHandler()

        with pytest.raises(RuntimeError, match="block_uuid argument required"):
            handler.run_tool({})

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_block_not_found(self, mock_logseq_class):
        """Test that a ValueError (block not found) returns an error TextContent."""
        mock_api = Mock()
        mock_api.get_block.side_effect = ValueError("Block 'bad-uuid' not found")
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()
        result = handler.run_tool({"block_uuid": "bad-uuid"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "Error: Block 'bad-uuid' not found" in result[0].text

    @patch.dict("os.environ", {"LOGSEQ_API_TOKEN": "test_token"})
    @patch("mcp_logseq.tools.logseq.LogSeq")
    def test_run_tool_generic_exception(self, mock_logseq_class, caplog):
        """Test that a generic exception returns a failed TextContent and logs the error."""
        import logging

        mock_api = Mock()
        mock_api.get_block.side_effect = Exception("Unexpected API failure")
        mock_logseq_class.return_value = mock_api

        handler = GetBlockToolHandler()

        with caplog.at_level(logging.ERROR, logger="mcp-logseq"):
            result = handler.run_tool({"block_uuid": "abc-123"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        assert "Failed to get block 'abc-123'" in result[0].text
        assert "Unexpected API failure" in result[0].text
        assert "Failed to get block" in caplog.text
