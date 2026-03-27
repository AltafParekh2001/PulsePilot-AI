import csv
import json
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET


AUTOMATION_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "automation_outputs")
SPREADSHEET_FORMATS = {"csv", "xlsx"}
TEXT_FILE_TYPES = {
    "txt": "",
    "md": "# Generated Document\n",
    "json": "{}\n",
    "html": "<!DOCTYPE html>\n<html>\n<head>\n    <meta charset=\"UTF-8\">\n    <title>Generated File</title>\n</head>\n<body>\n</body>\n</html>\n",
    "py": "# Generated Python file\n",
    "js": "// Generated JavaScript file\n",
    "css": "/* Generated CSS file */\n",
}
SPREADSHEET_NAMESPACE = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


class AutomationService:
    def __init__(self):
        self.app_base_url = os.getenv("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
        self.output_dir = AUTOMATION_OUTPUT_DIR
        self.sheets_dir = os.path.join(self.output_dir, "sheets")
        self.meetings_dir = os.path.join(self.output_dir, "meetings")
        self.workflows_dir = os.path.join(self.output_dir, "workflows")
        self.files_dir = os.path.join(self.output_dir, "files")
        self.sheet_registry_path = os.path.join(self.sheets_dir, "index.json")
        self.ensure_directories()

    def ensure_directories(self):
        os.makedirs(self.sheets_dir, exist_ok=True)
        os.makedirs(self.meetings_dir, exist_ok=True)
        os.makedirs(self.workflows_dir, exist_ok=True)
        os.makedirs(self.files_dir, exist_ok=True)

    def maybe_handle(self, user_input):
        prompt = str(user_input or "").strip()
        if not prompt:
            return None

        if prompt.startswith("/"):
            command, _, remainder = prompt.partition(" ")
            command = command.lower()
            params = self.parse_key_value_pairs(remainder)
            return self.dispatch_command(command, params)

        interpreted = self.interpret_natural_language(prompt)
        if interpreted is None:
            return None

        command, params = interpreted
        return self.dispatch_command(command, params)

    def dispatch_command(self, command, params):
        if command in {"/help", "/automation"}:
            return self.help_text()
        if command == "/sheet-create":
            return self.handle_sheet_create(params)
        if command == "/sheet-append":
            return self.handle_sheet_append(params)
        if command == "/meeting":
            return self.handle_meeting(params)
        if command == "/n8n":
            return self.handle_n8n(params)
        if command == "/file-create":
            return self.handle_file_create(params)

        raise ValueError("Unknown automation command. Use /help to see the supported commands.")

    def help_text(self):
        return (
            "Built-in automation commands available:\n"
            "/sheet-create title=Leads; headers=Name,Email,Source; format=xlsx\n"
            "/sheet-append id=SHEET_ID; values=Alice,alice@example.com,Website\n"
            "/meeting summary=Demo Call; start=2026-03-28T14:00:00+05:30; end=2026-03-28T14:30:00+05:30; attendees=user1@example.com,user2@example.com\n"
            "/n8n workflow=lead_capture; payload={\"name\":\"Alice\",\"email\":\"alice@example.com\"}\n"
            "/file-create name=notes; type=txt; content=Hello world\n\n"
            "Natural language also works:\n"
            "- create a google sheet named Leads with headers Name, Email, Source\n"
            "- create a csv file named leads with headers Name, Email, Source\n"
            "- append to spreadsheet id SHEET_ID values Alice, alice@example.com, Website\n"
            "- book a meeting summary Demo Call start 2026-03-28T14:00:00+05:30 end 2026-03-28T14:30:00+05:30\n"
            "- trigger workflow lead_capture with payload {\"name\":\"Alice\"}\n"
            "- create a json file named config with content {\"debug\": true}\n\n"
            "These automations are local and simple.\n"
            "- Sheets are saved as .xlsx by default unless CSV is requested.\n"
            "- Meetings are saved as .ics calendar files.\n"
            "- Workflow runs are saved as JSON logs.\n"
            "- Generic files are saved in the files folder.\n"
            "- No extra credentials are required."
        )

    def interpret_natural_language(self, prompt):
        lowered = prompt.lower()

        if "automation help" in lowered or lowered in {"help automation", "show automation help"}:
            return "/help", {}

        if self.is_sheet_create_request(lowered):
            return "/sheet-create", self.extract_sheet_create_params(prompt)
        if self.is_sheet_append_request(lowered):
            return "/sheet-append", self.extract_sheet_append_params(prompt)
        if self.is_meeting_request(lowered):
            return "/meeting", self.extract_meeting_params(prompt)
        if self.is_n8n_request(lowered):
            return "/n8n", self.extract_n8n_params(prompt)
        if self.is_file_create_request(lowered):
            return "/file-create", self.extract_file_create_params(prompt)
        return None

    def is_sheet_create_request(self, lowered_prompt):
        return (
            ("create" in lowered_prompt or "make" in lowered_prompt)
            and ("sheet" in lowered_prompt or "spreadsheet" in lowered_prompt or "csv" in lowered_prompt)
        )

    def is_sheet_append_request(self, lowered_prompt):
        return "append" in lowered_prompt and ("sheet" in lowered_prompt or "spreadsheet" in lowered_prompt)

    def is_meeting_request(self, lowered_prompt):
        return (
            ("meeting" in lowered_prompt or "calendar" in lowered_prompt or "event" in lowered_prompt)
            and any(keyword in lowered_prompt for keyword in ["book", "schedule", "create"])
        )

    def is_n8n_request(self, lowered_prompt):
        return any(word in lowered_prompt for word in ["workflow", "automation", "n8n"]) and any(
            keyword in lowered_prompt for keyword in ["trigger", "run", "call", "save"]
        )

    def is_file_create_request(self, lowered_prompt):
        file_keywords = [
            " file",
            "text file",
            "json file",
            "markdown file",
            "md file",
            "html file",
            "python file",
            "py file",
            "javascript file",
            "js file",
            "css file",
        ]
        return (
            any(keyword in lowered_prompt for keyword in ["create", "make", "generate", "write"])
            and any(keyword in lowered_prompt for keyword in file_keywords)
            and "sheet" not in lowered_prompt
            and "spreadsheet" not in lowered_prompt
        )

    def extract_sheet_create_params(self, prompt):
        params = {}
        title_match = re.search(r"(?:named|called|title)\s+(.+?)(?:\s+with\s+headers|\s*$)", prompt, re.IGNORECASE)
        headers_match = re.search(r"headers?\s*[:=]?\s+(.+)$", prompt, re.IGNORECASE)

        if title_match:
            params["title"] = self.strip_wrapping_quotes(title_match.group(1))
        if headers_match:
            params["headers"] = headers_match.group(1).strip()
        params["format"] = self.detect_sheet_format(prompt)
        return params

    def extract_sheet_append_params(self, prompt):
        params = {}
        id_match = re.search(r"(?:spreadsheet\s+id|sheet\s+id|id)\s*[:=]?\s*([A-Za-z0-9\-_]+)", prompt, re.IGNORECASE)
        title_match = re.search(r"(?:sheet|spreadsheet|file)\s+(?:named|called)?\s*([A-Za-z0-9 _-]+?)(?:\s+values|\s*$)", prompt, re.IGNORECASE)
        values_match = re.search(r"values?\s*[:=]?\s+(.+)$", prompt, re.IGNORECASE)

        if id_match:
            params["id"] = id_match.group(1).strip()
        if title_match:
            params["title"] = title_match.group(1).strip()
        if values_match:
            params["values"] = values_match.group(1).strip()
        return params

    def extract_meeting_params(self, prompt):
        params = {}
        summary_match = re.search(
            r"(?:summary|title|subject)\s*[:=]?\s*(.+?)(?:\s+start\s+|\s+end\s+|\s+attendees?\s+|\s+description\s+|$)",
            prompt,
            re.IGNORECASE,
        )
        start_match = re.search(r"start\s*[:=]?\s*([0-9T:\-+]+)", prompt, re.IGNORECASE)
        end_match = re.search(r"end\s*[:=]?\s*([0-9T:\-+]+)", prompt, re.IGNORECASE)
        attendees_match = re.search(r"attendees?\s*[:=]?\s*(.+?)(?:\s+description\s+|$)", prompt, re.IGNORECASE)
        description_match = re.search(r"description\s*[:=]?\s*(.+)$", prompt, re.IGNORECASE)

        if summary_match:
            params["summary"] = self.strip_wrapping_quotes(summary_match.group(1))
        if start_match:
            params["start"] = start_match.group(1).strip()
        if end_match:
            params["end"] = end_match.group(1).strip()
        if attendees_match:
            params["attendees"] = attendees_match.group(1).strip()
        if description_match:
            params["description"] = self.strip_wrapping_quotes(description_match.group(1))
        return params

    def extract_n8n_params(self, prompt):
        params = {}
        workflow_match = re.search(r"workflow\s*[:=]?\s*([A-Za-z0-9_\-]+)", prompt, re.IGNORECASE)
        payload_match = re.search(r"payload\s*[:=]?\s*(\{.+\})", prompt, re.IGNORECASE)

        if workflow_match:
            params["workflow"] = workflow_match.group(1).strip()
        if payload_match:
            params["payload"] = payload_match.group(1).strip()
        return params

    def extract_file_create_params(self, prompt):
        params = {}
        content_match = re.search(r"(?:with\s+content|content)\s*[:=]?\s*(.+)$", prompt, re.IGNORECASE)
        name_match = re.search(
            r"(?:named|called|name)\s+(.+?)(?:\s+with\s+content|\s+content\s*[:=]|\s*$)",
            prompt,
            re.IGNORECASE,
        )
        explicit_filename_match = re.search(r"([A-Za-z0-9 _-]+\.(?:txt|md|json|html|py|js|css))", prompt, re.IGNORECASE)

        if explicit_filename_match:
            filename = explicit_filename_match.group(1).strip()
            name, extension = os.path.splitext(filename)
            params["name"] = name.strip()
            params["type"] = extension.lstrip(".").lower()
        elif name_match:
            raw_name = self.strip_wrapping_quotes(name_match.group(1))
            name, extension = os.path.splitext(raw_name)
            if extension:
                params["name"] = name.strip()
                params["type"] = extension.lstrip(".").lower()
            else:
                params["name"] = raw_name

        params["type"] = params.get("type") or self.detect_file_type(prompt)
        if content_match:
            params["content"] = self.strip_wrapping_quotes(content_match.group(1))
        return params

    def parse_key_value_pairs(self, text):
        params = {}
        for raw_part in str(text or "").split(";"):
            part = raw_part.strip()
            if not part or "=" not in part:
                continue
            key, value = part.split("=", 1)
            params[key.strip().lower()] = value.strip()
        return params

    def parse_csv(self, value):
        return [item.strip() for item in str(value or "").split(",") if item.strip()]

    def detect_sheet_format(self, prompt):
        lowered = str(prompt or "").lower()
        if "csv" in lowered:
            return "csv"
        if any(keyword in lowered for keyword in ["google sheet", "google spreadsheet", "excel", "xlsx", "spreadsheet", "workbook"]):
            return "xlsx"
        return "xlsx"

    def detect_file_type(self, prompt):
        lowered = str(prompt or "").lower()
        mappings = {
            "json": ["json file", "json"],
            "md": ["markdown file", "markdown", "md file"],
            "html": ["html file", "html"],
            "py": ["python file", "python script", "py file"],
            "js": ["javascript file", "js file", "javascript"],
            "css": ["css file", "stylesheet"],
            "txt": ["text file", "txt file", "plain text"],
        }

        for file_type, keywords in mappings.items():
            if any(keyword in lowered for keyword in keywords):
                return file_type

        return "txt"

    def parse_payload(self, raw_payload):
        if not raw_payload:
            return {}
        try:
            parsed = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON payload. Example: payload={\"name\":\"Alice\"}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("The payload must be a JSON object.")
        return parsed

    def strip_wrapping_quotes(self, value):
        cleaned = str(value or "").strip()
        if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
            return cleaned[1:-1].strip()
        return cleaned

    def slugify(self, value):
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(value or "").strip().lower()).strip("-")
        return slug or "item"

    def build_public_url(self, relative_path):
        return f"{self.app_base_url}/automation-files/{relative_path.replace(os.sep, '/')}"

    def load_sheet_registry(self):
        if not os.path.exists(self.sheet_registry_path):
            return {}
        with open(self.sheet_registry_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def save_sheet_registry(self, registry):
        with open(self.sheet_registry_path, "w", encoding="utf-8") as handle:
            json.dump(registry, handle, indent=2)

    def handle_sheet_create(self, params):
        title = params.get("title") or "Automated Sheet"
        headers = self.parse_csv(params.get("headers", ""))
        file_format = self.normalize_sheet_format(params.get("format"))
        sheet = self.create_sheet(title, headers=headers, file_format=file_format)
        return (
            f"Local spreadsheet created successfully.\n"
            f"Title: {sheet['title']}\n"
            f"Sheet ID: {sheet['sheet_id']}\n"
            f"Format: {sheet['format'].upper()}\n"
            f"File link: {sheet['url']}"
        )

    def handle_sheet_append(self, params):
        target = params.get("id") or params.get("spreadsheet_id") or params.get("title")
        values = self.parse_csv(params.get("values", ""))
        if not target:
            raise ValueError("Missing sheet identifier. Use id=SHEET_ID or title=Sheet Name.")
        if not values:
            raise ValueError("Missing row values. Use values=col1,col2,col3.")

        result = self.append_sheet_row(target, values)
        return (
            f"Row appended successfully.\n"
            f"Sheet ID: {result['sheet_id']}\n"
            f"Format: {result['format'].upper()}\n"
            f"File link: {result['url']}"
        )

    def handle_meeting(self, params):
        summary = params.get("summary") or "Meeting"
        start = params.get("start")
        end = params.get("end")
        description = params.get("description", "")
        attendees = self.parse_csv(params.get("attendees", ""))

        if not start or not end:
            raise ValueError("Missing start or end time. Use ISO format like start=2026-03-28T14:00:00+05:30.")

        event = self.create_calendar_event(summary, start, end, description=description, attendees=attendees)
        return (
            f"Meeting file created successfully.\n"
            f"Summary: {event['summary']}\n"
            f"Start: {event['start']}\n"
            f"End: {event['end']}\n"
            f"Calendar file: {event['url']}"
        )

    def handle_n8n(self, params):
        workflow = params.get("workflow") or "general_workflow"
        payload = self.parse_payload(params.get("payload"))
        result = self.trigger_n8n_workflow(workflow, payload=payload)
        return (
            f"Local workflow run saved successfully.\n"
            f"Workflow: {result['workflow']}\n"
            f"Log file: {result['url']}\n"
            f"Saved at: {result['saved_at']}"
        )

    def handle_file_create(self, params):
        name = params.get("name") or "generated-file"
        file_type = self.normalize_file_type(params.get("type"))
        content = params.get("content")
        file_info = self.create_generic_file(name, file_type, content=content)
        return (
            f"File created successfully.\n"
            f"Name: {file_info['filename']}\n"
            f"Type: {file_info['type']}\n"
            f"File link: {file_info['url']}"
        )

    def normalize_sheet_format(self, value):
        normalized = str(value or "xlsx").strip().lower()
        if normalized not in SPREADSHEET_FORMATS:
            raise ValueError("Unsupported sheet format. Use csv or xlsx.")
        return normalized

    def normalize_file_type(self, value):
        normalized = str(value or "txt").strip().lower().lstrip(".")
        if normalized not in TEXT_FILE_TYPES:
            allowed_types = ", ".join(sorted(TEXT_FILE_TYPES))
            raise ValueError(f"Unsupported file type. Use one of: {allowed_types}.")
        return normalized

    def create_sheet(self, title, headers=None, file_format="xlsx"):
        registry = self.load_sheet_registry()
        sheet_id = uuid.uuid4().hex[:8]
        file_format = self.normalize_sheet_format(file_format)
        filename = f"{self.slugify(title)}-{sheet_id}.{file_format}"
        file_path = os.path.join(self.sheets_dir, filename)

        if file_format == "csv":
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                if headers:
                    writer.writerow(headers)
        else:
            rows = [headers] if headers else []
            self.write_xlsx(file_path, rows)

        registry[sheet_id] = {"title": title, "filename": filename, "format": file_format}
        self.save_sheet_registry(registry)

        relative_path = os.path.join("sheets", filename)
        return {
            "title": title,
            "sheet_id": sheet_id,
            "path": file_path,
            "format": file_format,
            "url": self.build_public_url(relative_path),
        }

    def append_sheet_row(self, target, values):
        registry = self.load_sheet_registry()
        sheet_id, sheet_info = self.resolve_sheet_target(target, registry)
        file_path = os.path.join(self.sheets_dir, sheet_info["filename"])
        file_format = self.get_sheet_format(sheet_info)

        if file_format == "csv":
            with open(file_path, "a", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(values)
        else:
            self.append_xlsx_row(file_path, values)

        relative_path = os.path.join("sheets", sheet_info["filename"])
        return {
            "sheet_id": sheet_id,
            "title": sheet_info["title"],
            "format": file_format,
            "url": self.build_public_url(relative_path),
        }

    def resolve_sheet_target(self, target, registry):
        cleaned_target = str(target or "").strip()
        if cleaned_target in registry:
            return cleaned_target, registry[cleaned_target]

        lowered_target = cleaned_target.lower()
        for sheet_id, info in registry.items():
            if info.get("title", "").strip().lower() == lowered_target:
                return sheet_id, info

        raise ValueError("Sheet not found. Create it first and use the returned Sheet ID.")

    def get_sheet_format(self, sheet_info):
        explicit_format = str(sheet_info.get("format", "")).strip().lower()
        if explicit_format in SPREADSHEET_FORMATS:
            return explicit_format

        extension = os.path.splitext(sheet_info.get("filename", ""))[1].lstrip(".").lower()
        return self.normalize_sheet_format(extension or "xlsx")

    def create_calendar_event(self, summary, start_iso, end_iso, description="", attendees=None):
        start_dt = self.parse_datetime(start_iso)
        end_dt = self.parse_datetime(end_iso)
        if end_dt <= start_dt:
            raise ValueError("The meeting end time must be after the start time.")

        meeting_id = uuid.uuid4().hex[:8]
        filename = f"{self.slugify(summary)}-{meeting_id}.ics"
        file_path = os.path.join(self.meetings_dir, filename)
        created_utc = datetime.now(timezone.utc)

        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write("BEGIN:VCALENDAR\n")
            handle.write("VERSION:2.0\n")
            handle.write("PRODID:-//Market Pulse Chatbot//EN\n")
            handle.write("BEGIN:VEVENT\n")
            handle.write(f"UID:{meeting_id}@market-pulse-chatbot\n")
            handle.write(f"DTSTAMP:{created_utc.strftime('%Y%m%dT%H%M%SZ')}\n")
            handle.write(f"DTSTART:{self.format_ics_datetime(start_dt)}\n")
            handle.write(f"DTEND:{self.format_ics_datetime(end_dt)}\n")
            handle.write(f"SUMMARY:{self.escape_ics_text(summary)}\n")
            if description:
                handle.write(f"DESCRIPTION:{self.escape_ics_text(description)}\n")
            for attendee in attendees or []:
                handle.write(f"ATTENDEE:mailto:{attendee}\n")
            handle.write("END:VEVENT\n")
            handle.write("END:VCALENDAR\n")

        relative_path = os.path.join("meetings", filename)
        return {
            "summary": summary,
            "start": start_iso,
            "end": end_iso,
            "url": self.build_public_url(relative_path),
        }

    def parse_datetime(self, value):
        try:
            return datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Invalid datetime. Use ISO format like 2026-03-28T14:00:00+05:30.") from exc

    def format_ics_datetime(self, dt_value):
        if dt_value.tzinfo is not None:
            utc_value = dt_value.astimezone(timezone.utc)
            return utc_value.strftime("%Y%m%dT%H%M%SZ")
        return dt_value.strftime("%Y%m%dT%H%M%S")

    def escape_ics_text(self, value):
        return (
            str(value)
            .replace("\\", "\\\\")
            .replace(";", r"\;")
            .replace(",", r"\,")
            .replace("\n", r"\n")
        )

    def trigger_n8n_workflow(self, workflow, payload=None):
        run_id = uuid.uuid4().hex[:8]
        filename = f"{self.slugify(workflow)}.jsonl"
        file_path = os.path.join(self.workflows_dir, filename)
        record = {
            "run_id": run_id,
            "workflow": workflow,
            "payload": payload or {},
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }

        with open(file_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")

        relative_path = os.path.join("workflows", filename)
        return {
            "workflow": workflow,
            "saved_at": record["saved_at"],
            "url": self.build_public_url(relative_path),
        }

    def create_generic_file(self, name, file_type, content=None):
        file_type = self.normalize_file_type(file_type)
        file_id = uuid.uuid4().hex[:8]
        base_name = self.slugify(name or "generated-file")
        filename = f"{base_name}-{file_id}.{file_type}"
        file_path = os.path.join(self.files_dir, filename)
        final_content = self.build_file_content(file_type, content, name)

        with open(file_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(final_content)

        relative_path = os.path.join("files", filename)
        return {
            "filename": filename,
            "type": file_type,
            "url": self.build_public_url(relative_path),
        }

    def build_file_content(self, file_type, content, name):
        if content is None or str(content).strip() == "":
            if file_type == "html":
                title = self.strip_wrapping_quotes(name or "Generated File")
                return (
                    "<!DOCTYPE html>\n"
                    "<html>\n"
                    "<head>\n"
                    "    <meta charset=\"UTF-8\">\n"
                    f"    <title>{title}</title>\n"
                    "</head>\n"
                    "<body>\n"
                    "</body>\n"
                    "</html>\n"
                )
            return TEXT_FILE_TYPES[file_type]

        text_content = str(content)
        if file_type == "json":
            try:
                parsed = json.loads(text_content)
            except json.JSONDecodeError as exc:
                raise ValueError("JSON file content must be valid JSON.") from exc
            return json.dumps(parsed, indent=2, ensure_ascii=True) + "\n"

        if file_type in {"txt", "md", "html", "py", "js", "css"} and not text_content.endswith("\n"):
            return text_content + "\n"

        return text_content

    def write_xlsx(self, file_path, rows):
        with zipfile.ZipFile(file_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", self.build_content_types_xml())
            archive.writestr("_rels/.rels", self.build_root_relationships_xml())
            archive.writestr("xl/workbook.xml", self.build_workbook_xml())
            archive.writestr("xl/_rels/workbook.xml.rels", self.build_workbook_relationships_xml())
            archive.writestr("xl/styles.xml", self.build_styles_xml())
            archive.writestr("xl/worksheets/sheet1.xml", self.build_sheet_xml(rows))

    def append_xlsx_row(self, file_path, values):
        with zipfile.ZipFile(file_path, "r") as archive:
            existing_files = {name: archive.read(name) for name in archive.namelist()}

        sheet_bytes = existing_files.get("xl/worksheets/sheet1.xml")
        if sheet_bytes is None:
            raise ValueError("The spreadsheet file is missing sheet data.")

        root = ET.fromstring(sheet_bytes)
        sheet_data = root.find(f"{{{SPREADSHEET_NAMESPACE}}}sheetData")
        if sheet_data is None:
            sheet_data = ET.SubElement(root, f"{{{SPREADSHEET_NAMESPACE}}}sheetData")

        row_index = len(sheet_data.findall(f"{{{SPREADSHEET_NAMESPACE}}}row")) + 1
        max_columns = max([len(values), *self.get_existing_row_widths(sheet_data)])
        sheet_data.append(self.build_sheet_row(row_index, values))
        self.update_sheet_dimension(root, row_index, max_columns)
        existing_files["xl/worksheets/sheet1.xml"] = ET.tostring(root, encoding="utf-8", xml_declaration=True)

        with zipfile.ZipFile(file_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in existing_files.items():
                archive.writestr(name, data)

    def build_content_types_xml(self):
        return (
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
            "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
            "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
            "<Override PartName=\"/xl/workbook.xml\" "
            "ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/>"
            "<Override PartName=\"/xl/worksheets/sheet1.xml\" "
            "ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>"
            "<Override PartName=\"/xl/styles.xml\" "
            "ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml\"/>"
            "</Types>"
        )

    def build_root_relationships_xml(self):
        return (
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
            "<Relationship Id=\"rId1\" "
            "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" "
            "Target=\"xl/workbook.xml\"/>"
            "</Relationships>"
        )

    def build_workbook_xml(self):
        return (
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" "
            "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">"
            "<sheets><sheet name=\"Sheet1\" sheetId=\"1\" r:id=\"rId1\"/></sheets>"
            "</workbook>"
        )

    def build_workbook_relationships_xml(self):
        return (
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
            "<Relationship Id=\"rId1\" "
            "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" "
            "Target=\"worksheets/sheet1.xml\"/>"
            "<Relationship Id=\"rId2\" "
            "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" "
            "Target=\"styles.xml\"/>"
            "</Relationships>"
        )

    def build_styles_xml(self):
        return (
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<styleSheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\">"
            "<fonts count=\"1\"><font><sz val=\"11\"/><name val=\"Calibri\"/></font></fonts>"
            "<fills count=\"1\"><fill><patternFill patternType=\"none\"/></fill></fills>"
            "<borders count=\"1\"><border><left/><right/><top/><bottom/><diagonal/></border></borders>"
            "<cellStyleXfs count=\"1\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\"/></cellStyleXfs>"
            "<cellXfs count=\"1\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\" xfId=\"0\"/></cellXfs>"
            "<cellStyles count=\"1\"><cellStyle name=\"Normal\" xfId=\"0\" builtinId=\"0\"/></cellStyles>"
            "</styleSheet>"
        )

    def build_sheet_xml(self, rows):
        ET.register_namespace("", SPREADSHEET_NAMESPACE)
        root = ET.Element(f"{{{SPREADSHEET_NAMESPACE}}}worksheet")
        if rows:
            dimension = ET.SubElement(root, f"{{{SPREADSHEET_NAMESPACE}}}dimension")
            dimension.set("ref", f"A1:{self.column_letter(len(rows[0]))}{len(rows)}")

        sheet_data = ET.SubElement(root, f"{{{SPREADSHEET_NAMESPACE}}}sheetData")
        for row_index, row_values in enumerate(rows, start=1):
            sheet_data.append(self.build_sheet_row(row_index, row_values))

        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def build_sheet_row(self, row_index, values):
        row = ET.Element(f"{{{SPREADSHEET_NAMESPACE}}}row", {"r": str(row_index)})
        for column_index, value in enumerate(values, start=1):
            cell = ET.SubElement(
                row,
                f"{{{SPREADSHEET_NAMESPACE}}}c",
                {"r": f"{self.column_letter(column_index)}{row_index}", "t": "inlineStr"},
            )
            inline_string = ET.SubElement(cell, f"{{{SPREADSHEET_NAMESPACE}}}is")
            text_node = ET.SubElement(inline_string, f"{{{SPREADSHEET_NAMESPACE}}}t")
            text_node.text = str(value)
        return row

    def update_sheet_dimension(self, root, row_count, column_count):
        if column_count <= 0:
            return

        dimension = root.find(f"{{{SPREADSHEET_NAMESPACE}}}dimension")
        if dimension is None:
            dimension = ET.Element(f"{{{SPREADSHEET_NAMESPACE}}}dimension")
            root.insert(0, dimension)
        dimension.set("ref", f"A1:{self.column_letter(column_count)}{row_count}")

    def get_existing_row_widths(self, sheet_data):
        widths = []
        for row in sheet_data.findall(f"{{{SPREADSHEET_NAMESPACE}}}row"):
            widths.append(len(row.findall(f"{{{SPREADSHEET_NAMESPACE}}}c")))
        return widths

    def column_letter(self, index):
        letters = []
        while index > 0:
            index, remainder = divmod(index - 1, 26)
            letters.append(chr(65 + remainder))
        return "".join(reversed(letters))
