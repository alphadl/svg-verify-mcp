# Contributing to SVG Verify MCP

Start with a small failing SVG and an explicit edit. State the renderer versions, installed fonts, input size, target ID and allowed rectangle. A diagram you have permission to publish is best. If the original is private, create a minimal synthetic example. Reports and screenshots may expose the artwork and local diagnostics.

Before sending a pull request, run the following in a fresh virtual environment with Inkscape and librsvg installed.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
svg-verify demo --cross --out review
```

A new check should include one example it accepts, one it rejects and a case where the evidence is incomplete. Keep renderers isolated from user paths. Preserve original inputs, fail closed when a required engine is unavailable and avoid weakening existing checks to improve a benchmark score.

For benchmark changes, describe the selection rule, compare the same files and engines, and include failures and skipped cases. Do not commit the downloaded corpus. See [sources](benchmarks/SOURCES.md).

Report security issues privately using the repository's security reporting option if enabled, or contact the maintainer using the profile link on GitHub. Avoid posting sensitive files or exploit details in a public issue.

## Release checks for maintainers

Run the Verify workflow manually to include the CPU ComfyUI queue and a separate Qwen static sample check. A signed download may expire. Inspect the reported file count before claiming coverage.

Use the Publish SVG Verify workflow on main. First select `github`. The build verifies a wheel built through the sdist, runs real MCP calls and uploads versioned artifacts with checksums. The GitHub job tags exactly that commit.

Configure PyPI trusted publishing for `alphadl/svg-verify-mcp`, `release.yml`, environment `pypi`. Select `publish` on the unchanged release commit. The workflow reuses the wheel and sdist from the GitHub release and verifies both public digests, pip, uvx and the desktop launch command. Only then does the `mcp-registry` job authenticate via GitHub OIDC and publish `server.json`. Use `registry` for a registry retry after successful PyPI publication. Check the public record before retrying an interrupted publication.
