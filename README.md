# freebloodhand

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-wordmark-dark.svg">
  <img alt="freebloodhand" src="docs/assets/logo-wordmark.svg" width="360">
</picture>

This is an **unofficial** Blood prototype of the command-line core of [FreeHand](https://github.com/microsoft/FreeHand). It is not a Microsoft product, and it is not the full FreeHand app.

FreeHand is an agent: you sign in with a ChatGPT subscription, type a task, and the model can run bash commands on your computer and edit its own conversation file.

This repo rewrites that small core in [Blood](https://github.com/anomalyco/blood) 0.0.22. The Python source was used only as a reference. It was not copied into this repo.

## What works

- Sign in with a ChatGPT subscription (`login`)
- Keep the sign-in on disk, refresh it, show status, and sign out (`status`, `logout`)
- Call OpenAI's Responses API with that subscription token, and print the reply as it arrives
- Run the agent loop: one bash tool, a conversation file the model can edit, a one-shot mode, and an interactive prompt
- In a real terminal, keep a boxed input line at the bottom, with a status line above it

## What was not ported

Web UI, desktop app, MCP, Anthropic, Copilot, Vertex, the full FreeHand terminal UI, snapshots, session resume, images, and other extras. The remaining steps are listed in `docs/PLAN.md`.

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

The code lives in `src/`: sign-in in `src/auth/`, the model client in `src/model/`, the agent loop in `src/agent/`, the terminal commands in `src/cli/`, and a small entry in `src/main.blood`. Tests are in `tests/`. The benchmark is in `bench/`. Longer notes are in `docs/`.

`login` opens the browser. Sign in with the ChatGPT account that has the subscription, and allow plan usage. After that:

```sh
./freebloodhand status
./freebloodhand -p "List the files in this folder and say how many there are."
./freebloodhand
```

`./freebloodhand` with no arguments opens the interactive prompt. In a terminal, the screen follows FreeHand: the logo, two thin rules, `› Ask anything · / commands · @ files`, and `? for shortcuts`. The reply appears as the model writes it. `/help` lists the commands. If the input or the output is not a terminal, the plain `>` prompt is used instead. `./freebloodhand -h` prints help.

The longer plan for the missing FreeHand pieces is in `docs/PLAN.md`.

You need `curl` and `bash` on the machine. macOS already includes both.

## Build on Linux

Linux needs glibc 2.27+, Clang 16+, and an Intel Haswell / AMD Zen CPU or newer.

```sh
curl -fsSL https://github.com/anomalyco/blood/raw/v0.0.22/tools/install/install.sh -o install.sh && sh install.sh --version 0.0.22
export PATH="$HOME/.blood/bin:$PATH"
blood build
blood check
blood lint
blood test
./freebloodhand login
```

Tests need `python3` only to run a local mock server. The product itself does not use Python.

## Where the sign-in is stored

Credentials live in `~/.freebloodhand/auth.json`. The home directory is mode 0700 and `auth.json` is mode 0600. Tokens are never printed. Set `FREEBLOODHAND_HOME` to use another folder.

Conversation files live under `~/.freebloodhand/sessions/` in 0700 directories, and each `transcript.json` is written as 0600.

## HTTPS and temporary files

This prototype does **not** use Blood's TLS package. Blood 0.0.22 describes that TLS code as pre-alpha and unaudited, and says not to use it in production.

Instead, every HTTPS call goes through the system `curl`. `curl` uses the operating system's TLS stack (on a Mac, Apple's; on Linux, usually OpenSSL). That stack is widely used and independently maintained.

What the code does with secrets and temp files:

- The private home directory is created or tightened to mode 0700.
- Each `curl` call creates four temp files with unpredictable names inside `~/.freebloodhand/tmp` (or `$FREEBLOODHAND_HOME/tmp`). The temp directory is mode 0700. Each temp file is mode 0600.
- The request body is written to one 0600 file and passed to `curl` as `--data-binary @file`.
- Request headers, including `Authorization`, are written to another 0600 file and passed to `curl` as `-H @file`. Tokens are not placed on the `curl` command line.
- `curl` writes response headers and the response body, which can contain tokens, into the other two 0600 files.
- Those four temp files are deleted after the call, including when `curl` fails, the status is not 2xx, or the reply cannot be read.
- At startup, leftover files in the temp directory from a crashed run are deleted.
- `logout` tries to revoke the refresh token, then deletes `auth.json`, the temp directory, and saved conversation copies under `sessions/`. It prints what it removed. It keeps `host_id`, which is not a token.

Tradeoff: the program depends on `curl` being installed. While a call is in flight, the token exists in those 0600 files. That is safer for a sign-in token than shipping unaudited TLS, and weaker than a fully audited in-process TLS library.

Local tests talk to `http://127.0.0.1` mock servers. Those calls are not HTTPS.

PKCE uses Blood's SHA-256 helper for a local hash. That is not a network TLS connection.

## Known limits

- Real ChatGPT sign-in was not tried here: this environment has no ChatGPT account.
- The startup screen, the input rules, and the footer follow FreeHand 0.1.3. Several slash commands and keys are listed but not all of them do FreeHand's work yet; `docs/PLAN.md` says which. A window resize is picked up on the next key press. If the program is killed during a turn, run `reset` if the terminal scroll area looks stuck.
- Piped input, including the tests, keeps the plain `>` prompt.
- Login waits for the browser callback; a 10-minute timeout is intended, but a stuck browser can still sit on the local listener.
- Live printing follows `response.output_text.delta` events. If a reply arrives with no deltas, the finished text is printed at the end.
- The default model is `gpt-6.1-sol`. Override with `FREEBLOODHAND_MODEL`.
- `--new-account` is not implemented.
- Bash commands run as `bash -lc` in the current folder, with a timeout. There is no extra sandbox.

## Benchmark against Python FreeHand

`./bench/run.sh` builds this prototype, clones the owner's FreeHand fork as an unmodified reference, points both tools at the same local mock model, and writes `bench/RESULTS.md`. Details are in `bench/README.md`.

## Tests

```sh
blood test
```

The tests cover token parsing, refresh against a local mock server, request building, streamed reply assembly, live printing of the first delta before the mock stream ends, transcript edits, one agent-loop turn that runs bash against a mock model, the line editor, the plain prompt when the terminal is not a TTY, temp-file permissions, temp-file deletion after success and after an error, no leftover files after a mock streaming call, and logout cleanup.

## License

MIT. See `LICENSE` (Microsoft copyright, from FreeHand) and `THIRD_PARTY_NOTICES.md`.
