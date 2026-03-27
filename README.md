# Market Pulse Chatbot

A Flask-based AI chatbot with a polished web interface, streaming replies, multi-chat history, AI-generated conversation titles, and built-in local automation tools for spreadsheets, files, meetings, and workflow logs.

## Overview

This project combines a responsive chat UI with a Hugging Face powered backend. Users can create multiple chats, switch between conversations from the sidebar, expand the chat into a full-view layout, and stream assistant responses in real time.

Alongside the chatbot experience, the app also includes lightweight local automation features. It can create `.xlsx` or `.csv` spreadsheets, generate common file types such as `.txt` and `.json`, create `.ics` meeting files, and save simple workflow runs as JSON logs.

## Features

- Real-time streaming chat responses
- Multiple saved conversations in a sidebar
- AI-generated conversation titles instead of raw first-message labels
- Desktop full-chat view toggle
- Local storage based chat persistence
- Responsive UI for desktop and mobile
- Built-in automation commands
- Local file outputs for spreadsheets, documents, calendar files, and workflow records

## Tech Stack

- Python
- Flask
- Hugging Face Inference API
- Vanilla JavaScript
- HTML and CSS

## Project Structure

```text
Chatbot/
|-- app.py
|-- chatbot_logic.py
|-- automation.py
|-- requirements.txt
|-- .env.example
|-- templates/
|   `-- index.html
|-- static/
|   |-- app.js
|   `-- style.css
`-- automation_outputs/
    |-- files/
    |-- sheets/
    |-- meetings/
    `-- workflows/
```

## Getting Started

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd Chatbot
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv myenv
.\myenv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env` and update the values:

```env
HF_TOKEN=hf_your_token_here
FLASK_SECRET_KEY=change-me
APP_BASE_URL=http://127.0.0.1:5000
```

### 5. Run the application

```bash
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `HF_TOKEN` | Yes for AI chat | Hugging Face token used for model inference |
| `FLASK_SECRET_KEY` | Recommended | Flask secret key for app security |
| `APP_BASE_URL` | Optional | Base URL used when generating links to automation files |

## How It Works

### Chat

- The frontend sends user messages to `/api/chat/stream`
- The backend streams model output chunk by chunk
- The conversation history is preserved in the browser using local storage
- After the reply finishes, the backend generates a cleaner AI title for the chat

### Automation

The chatbot can also interpret automation-style prompts and save local output files:

- Spreadsheet files in `automation_outputs/sheets`
- Generated files in `automation_outputs/files`
- Calendar files in `automation_outputs/meetings`
- Workflow logs in `automation_outputs/workflows`

## Example Automation Prompts

### Sheet creation

```text
create a google sheet named Leads with headers Name, Email, Source
```

### Append sheet row

```text
append to spreadsheet id SHEET_ID values Alice, alice@example.com, Website
```

### Generic file creation

```text
create a json file named config with content {"debug": true}
```

### Meeting creation

```text
book a meeting summary Demo Call start 2026-03-28T14:00:00+05:30 end 2026-03-28T14:30:00+05:30
```

### Workflow log

```text
trigger workflow lead_capture with payload {"name":"Alice"}
```

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Main chat interface |
| `GET` | `/health` | Health check with model and token status |
| `POST` | `/api/chat` | Standard non-streaming chat response |
| `POST` | `/api/chat/stream` | Streaming chat response |
| `GET` | `/automation-files/<path>` | Serve generated automation files |

## Troubleshooting

### `API error: [Errno 11001] getaddrinfo failed`

This usually means your machine could not resolve the Hugging Face endpoint over the network.

Things to check:

- Make sure you are connected to the internet
- Confirm that Hugging Face is reachable from your network
- Check whether a VPN, proxy, firewall, or DNS issue is blocking access
- Verify that your `HF_TOKEN` is set correctly in `.env`

### Permission error from Hugging Face

If you get a permission-related message, create a Hugging Face token with access to Inference Providers and update `HF_TOKEN`.

### Chat works poorly without a token

Without a valid Hugging Face token, model-backed chat features will fail. Local automation commands can still work if they do not require inference.

## Notes

- Generated chat history is stored in the browser, not in a database
- Automation outputs are stored locally inside `automation_outputs`
- This project is a good starting point for expanding into a broader AI assistant or internal operations tool

## License

Add your preferred license here before publishing the repository.
