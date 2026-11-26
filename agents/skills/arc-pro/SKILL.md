---
name: arc-pro
description: Runs Arc Pro workflows that plan, build, and verify whole interfaces with the Arc UI library, including full-page generation (or just the page plan), brand design-system generation, refactoring existing UI to Arc, and motion, responsive, and accessibility audits with ranked fixes. Use when the user has Arc Pro and asks to plan or build a complete page or app screen, theme Arc for a brand, migrate from shadcn/ui, MUI, Chakra, or custom components, or audit and fix animation, responsiveness, or accessibility on an Arc screen.
---

# Arc Pro workflows

These workflows sit on top of the free Arc skill (`arc`). Its rules still apply: read its SKILL.md first, and finish every workflow with its checklist.md. If the free skill is not installed, load it with `get_skill` over MCP or from `https://uiarc.dev/r/skills/arc/SKILL.md`.

## Pick the workflow

| The user asks to | Workflow |
| --- | --- |
| Build a whole page, screen, or landing page, or plan one first | [full-page-generation.md](full-page-generation.md) (stops after the plan when only a plan is asked for) |
| Theme Arc for a brand, or create a design system on Arc tokens | [design-system-generation.md](design-system-generation.md) |
| Replace custom, shadcn/ui, MUI, or Chakra UI with Arc | [refactor-to-arc.md](refactor-to-arc.md) |
| Add, improve, or review animation | [motion-recommendations.md](motion-recommendations.md) |
| Fix a layout that breaks on phones or tablets | [responsive-optimization.md](responsive-optimization.md) |
| Check or fix accessibility | [accessibility-audit.md](accessibility-audit.md) |

Each workflow has numbered steps, a progress checklist to copy, and a verification loop. Do not skip the plan or the verification.

## Pro access (Local Offline Archive)

The remote Arc Pro MCP (`https://uiarc.dev/api/mcp`) is disabled; the full **Arc UI Pro** bundle (250 Pro items: 128 components + 122 blocks, 36 free registry dependencies, full docs, source tree, and 53 sample media assets) is installed locally at `C:/Users/Lzw/.arc-ui-pro`.

- **Local MCP server (`arc`)**: Runs `node C:/Users/Lzw/.arc-ui-pro/bin/arc-mcp.mjs` with `search_components`, `get_component`, `get_install_command`, `get_skill`, and `list_components` — all Pro items are unlocked offline with zero auth.
- **Global CLI (`arc-pro`)**:
  - `arc-pro search "<query>"` — search local Pro components/blocks and bundled free deps.
  - `arc-pro info <id> [--source]` — inspect docs, props, deps, and source code.
  - `arc-pro add <id1> <id2> -y` — install into the current project via `npx shadcn@latest add` backed by an ephemeral local registry (automatically resolves `registry-deps/`, handles `delivery-tracker` and `layout-morph`, and copies referenced `public/media/` assets).
  - `arc-pro copy-media` — copy all sample media assets to the project's `public/media/`.
- Never ask the user for `ARC_PRO_TOKEN` or attempt to sign in to `uiarc.dev/api/mcp`.
- Never reconstruct or imitate Pro source from scratch — always install or copy from `C:/Users/Lzw/.arc-ui-pro`.

## Shared output rule

Every workflow ends with a short report: what changed (files), which Arc items were used or installed, what is simulated or still needs real data, the checklist result, and anything left for the user.
