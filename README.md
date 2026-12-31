# freebloodhand

This is an **unofficial** Blood prototype of the command-line core of [FreeHand](https://github.com/microsoft/FreeHand). It is not a Microsoft product, and it is not the full FreeHand app.

FreeHand is an agent: you sign in with a ChatGPT subscription, type a task, and the model can run bash commands on your computer and edit its own conversation file.

This repo rewrites that small core in [Blood](https://github.com/anomalyco/blood) 0.0.22. The Python source was used only as a reference. It was not copied into this repo.

## What works

- Sign in with a ChatGPT subscription (`login`)
- Keep the sign-in on disk, refresh it, show status, and sign out (`status`, `logout`)
- Call OpenAI's Responses API with that subscription token, including streamed replies
- Run the agent loop: one bash tool, a conversation file the model can edit, a one-shot mode, and a simple interactive prompt

## What was not ported

Web UI, desktop app, MCP, Anthropic, Copilot, Vertex, the rich terminal UI, snapshots, session resume, images, and other extras.

## First command to try on a Mac (Apple Silicon)

Install Apple's command-line tools if needed (`xcode-select --install`), then:

```sh
curl -fsSL https://github.com/anomalyco/blood/raw/v0.0.22/tools/install/install.sh -o install.sh && sh install.sh --version 0.0.22
export PATH="$HOME/.blood/bin:$PATH"
blood --version
```

Then, from this repository:

```sh
blood build
./freebloodhand login
```

`login` opens the browser. Sign in with the ChatGPT account that has the subscription, and allow plan usage. After that:

```sh
./freebloodhand status
./freebloodhand -p "List the files in this folder and say how many there are."
./freebloodhand
```

In the interactive prompt, type a task and press Enter. Type `/quit` to leave.

You need `curl` and `bash` on the machine. macOS already includes both.

## Build on Linux

Linux needs glibc 2.27+, Clang 16+, and an Intel Haswell / AMD Zen CPU or newer.

```sh
curl -fsSL https://github.com/anomalyco/blood/raw/v0.0.22/tools/install/install.sh -o install.sh && sh install.sh --version 0.0.22
export PATH="$HOME/.blood/bin:$PATH"
blood build
blood test
./freebloodhand login
```

Tests need `python3` only to run a local mock server. The product itself does not use Python.

## Where the sign-in is stored

Credentials live in `~/.freebloodhand/auth.json` (mode 0600). Tokens are never printed. Set `FREEBLOODHAND_HOME` to use another folder.

## HTTPS choice

This prototype does **not** use Blood's TLS package. Blood 0.0.22 describes that TLS code as pre-alpha and unaudited, and says not to use it in production.

Instead, every HTTPS call goes through the system `curl`. `curl` uses the operating system's TLS stack (on a Mac, Apple's; on Linux, usually OpenSSL). That stack is widely used and independently maintained.

Tradeoff: the program depends on `curl` being installed, and request bodies are written to a private temporary file before `curl` sends them. That is safer for a sign-in token than shipping unaudited TLS, and weaker than a fully audited in-process TLS library.

Local tests talk to `http://127.0.0.1` mock servers. Those calls are not HTTPS.

PKCE uses Blood's SHA-256 helper for a local hash. That is not a network TLS connection.

## Known limits

- Real ChatGPT sign-in was not tried here: this environment has no ChatGPT account.
- The interactive prompt is a plain `>` line reader, not FreeHand's full terminal UI.
- Login waits for the browser callback; a 10-minute timeout is intended, but a stuck browser can still sit on the local listener.
- Model calls wait for the full streamed reply, then print the final answer. Tokens are not painted live as they arrive.
- The default model is `gpt-6.1-sol`. Override with `FREEBLOODHAND_MODEL`.
- `--new-account` is not implemented.
- Bash commands run as `bash -lc` in the current folder, with a timeout. There is no extra sandbox.

## Tests

```sh
blood test
```

The tests cover token parsing, refresh against a local mock server, request building, streamed reply assembly, transcript edits, and one agent-loop turn that runs bash against a mock model.

## License

MIT. See `LICENSE` (Microsoft copyright, from FreeHand) and `THIRD_PARTY_NOTICES.md`.
