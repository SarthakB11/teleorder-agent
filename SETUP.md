# Project Setup Guide

This document outlines the steps to set up and run the project from scratch.

## Prerequisites

Before you begin, ensure you have the following installed:

*   **Git**: For cloning the repository.
*   **Python 3.9+**: The project is developed with Python.
*   **uv**: A fast Python package installer and resolver. If you don't have it, install it with `pip install uv`.

## 1. Clone the Repository

First, clone the project repository to your local machine:

```bash
git clone <repository_url>
cd teleorder-agent
```
*(Replace `<repository_url>` with the actual URL of your repository.)*

## 2. Install Dependencies

This project uses `uv` for dependency management.

```bash
uv sync
```

This command will install all the necessary packages defined in `pyproject.toml` and `uv.lock`.

## 3. Environment Variables

The project requires certain environment variables to run. Create a file named `.env.local` in the root of your project directory.

A typical `.env.local` file might look like this (you'll need to fill in your actual values):

```
# Example .env.local
LIVEKIT_URL="ws://localhost:7880"
LIVEKIT_API_KEY="YOUR_LIVEKIT_API_KEY"
LIVEKIT_API_SECRET="YOUR_LIVEKIT_API_SECRET"
# Other environment variables specific to your agents (e.g., OpenAI API Key, etc.)
OPENAI_API_KEY="YOUR_OPENAI_API_KEY"
```
*(Make sure to replace placeholder values with your actual API keys and URLs.)*

## 4. LiveKit Server (Optional, but recommended for local development)

If you are running a local LiveKit server, you can use the `lk` CLI tool provided in the `lk_2.13.2_windows_amd64/` directory.

To start a LiveKit server using the provided executable:

```bash
# From the project root
.\lk_2.13.2_windows_amd64\lk.exe server
```
*(This command will start a LiveKit server instance using the local executable.)*

## 5. Running the Agents

### teleorder_agent.py

This is likely your main agent. To run it:

```bash
python teleorder_agent.py
```

### livekit-voice-agent

This is a sub-project or component. Navigate into its directory and run it:

```bash
cd livekit-voice-agent
python agent.py # Or whatever the main script is called
cd .. # Go back to root if needed
```
*(You might need to activate a virtual environment or ensure dependencies are correctly resolved for this sub-project if it has its own `pyproject.toml`.)*

## 6. Gitignore Recommendations

It is highly recommended to add the following to your `.gitignore` file to prevent committing sensitive or platform-specific files:

```
# .gitignore
.env.local
lk_2.13.2_windows_amd64/
```
If these are not already in your `.gitignore`, please add them.
