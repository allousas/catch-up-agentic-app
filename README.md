# Google Chat Catch-Up Agentic Workflow

An agentic workflow that reads your unread Google Chat messages, triages them by priority using LLM reasoning (Amazon Bedrock), and sends you a concise catch-up summary.

**Fully done with claude code.**

## Architecture

A sequential 5-step pipeline. Only steps 2 and 3 use LLM reasoning — the rest are direct API calls.

```
1. Fetch            → get unread messages from Google Chat API
2. Triage Agent     → classify messages (mentions / important / team updates / non-important)
3. Summariser Agent → produce a human-readable catch-up summary
4. Inform           → send the summary to a Google Chat space
5. Clean up         → mark processed spaces/threads as read
```

### Agents

| Agent | Purpose |
|-------|---------|
| **Triage Agent** | Classifies each thread into mentions, important, team updates, or non-important |
| **Summariser Agent** | Turns the triage output into a concise summary with clickable Google Chat links |

## Project Structure

```
catch-up-agentic-app/
├── src/
│   ├── agents/
│   │   ├── triage_agent.py
│   │   └── summariser_agent.py
│   ├── infrastructure/gchat/
│   │   ├── auth.py          # OAuth2 credential loading
│   │   ├── spaces.py        # Space resolution
│   │   ├── messages.py      # Send messages
│   │   ├── unread.py        # Fetch unread messages
│   │   ├── read_state.py    # Get/update space read state
│   │   └── mark_read.py     # Mark messages as read
│   ├── catchup_workflow.py   # Main workflow orchestration
│   └── settings.py           # Configuration (YAML + env var overrides)
├── config/
│   └── settings.yml          # Base configuration
├── main.py
└── pyproject.toml
```

## Setup

### 1. Install dependencies

```bash
poetry install
```

### 2. Set up Google Chat OAuth2 credentials

The app authenticates to Google Chat using an OAuth2 token file.

#### Create a Google Cloud project and enable the API

1. Go to the [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Navigate to **APIs & Services > Library**
4. Search for **Google Chat API** and click **Enable**

#### Create OAuth2 credentials

1. Go to **APIs & Services > Credentials**
2. Click **Create Credentials > OAuth client ID**
3. Choose **Desktop app** as the application type
4. Download the credentials JSON file

#### Required OAuth scopes

When authorising, the app needs the following scopes:

- `https://www.googleapis.com/auth/chat.spaces.readonly` — list and resolve spaces
- `https://www.googleapis.com/auth/chat.messages` — read and send messages
- `https://www.googleapis.com/auth/chat.memberships.readonly` — check space membership counts
- `https://www.googleapis.com/auth/chat.users.readstate` — read/update read state for cleanup

#### Generate a token file

If you already have a `token.json` from another Google Chat app with the scopes above, you can reuse it directly.

Otherwise, generate one using the Google auth library:

```python
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/chat.spaces.readonly",
    "https://www.googleapis.com/auth/chat.messages",
    "https://www.googleapis.com/auth/chat.memberships.readonly",
    "https://www.googleapis.com/auth/chat.users.readstate",
]

flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
creds = flow.run_local_server(port=0)

with open("token.json", "w") as f:
    f.write(creds.to_json())
```

The resulting `token.json` must contain: `client_id`, `client_secret`, and `refresh_token`.

#### Point the app at your token

```bash
export GCHAT_TOKEN_PATH=/path/to/your/token.json
```

If not set, the app looks for `token.json` in the current directory.

### 3. Configure AWS credentials (for Bedrock)

The triage and summariser agents run on Amazon Bedrock. Make sure your AWS credentials are configured:

```bash
# Option A: environment variables
export AWS_ACCESS_KEY_ID=...
export AWS_SECRET_ACCESS_KEY=...
export AWS_SESSION_TOKEN=...   # if using temporary credentials

# Option B: AWS CLI profile
aws configure
```

The Bedrock model and region are configured in `config/settings.yml`. You can override them with env vars:

```bash
export BEDROCK_MODEL__MODEL_ID=your-model-arn
export BEDROCK_MODEL__REGION=eu-central-1
```

### 4. Configure the summary channel

Edit `config/settings.yml` to set the Google Chat space where summaries are posted:

```yaml
google_chat_summary_channel: your-space-name
```

Or override with an env var:

```bash
export GOOGLE_CHAT_SUMMARY_CHANNEL=your-space-name
```

## Usage

```bash
poetry run python main.py
```

## Features

- **LLM-powered triage**: Classifies messages into mentions, important, team updates, and non-important
- **Clickable summaries**: Summary includes direct links to Google Chat threads
- **Automatic cleanup**: Marks processed messages as read (excluding the summary channel)
- **Configurable**: YAML base config with env var overrides via pydantic-settings

## Known Limitations

- **No tests**: Tests have not been written yet.
- **Threads not marked as read**: The Google Chat API does not currently support marking individual threads as read, so only space-level read state is updated during cleanup.

## Dependencies

- **strands-agents** (^1.23.0) — Agent orchestration framework
- **google-api-python-client** — Google Chat API client
- **google-auth-httplib2** — Google OAuth2 authentication
- **pydantic** / **pydantic-settings** — Configuration management
- **pyyaml** — YAML config parsing
- **Python** >=3.11
