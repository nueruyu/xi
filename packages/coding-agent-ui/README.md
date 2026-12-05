# coding-agent-ui

React controls and content views for coding workbenches. The package renders
the data it receives. It provides reusable coding-agent and workspace views,
but does not depend on a host's domain models, permissions, or API transport.

```tsx
import { CopyProvider, FileDiffs, MessageMarkdown } from 'coding-agent-ui'

export function Result({ answer, patch }: { answer: string; patch: string }) {
  return (
    <CopyProvider>
      <MessageMarkdown text={answer} />
      <FileDiffs patch={patch} />
    </CopyProvider>
  )
}
```

The controls are built on Base UI and require React 19. The stylesheet is for
Tailwind CSS 4. Import it from the application's CSS entry after Tailwind.

```css
@import 'tailwindcss';
@import 'coding-agent-ui/styles.css';
```

Use `Stack`, `Row`, `Grid`, `ScrollArea` and `Container` for layout.
`Input`, `Textarea`, `Field` and `Form` share field styling. `Disclosure`,
`OutputBlock`, `Notice`, `StatusIndicator` and the search result components
provide consistent content views. `SplitPane` and `ResizeHandle` are controlled;
the host decides pane visibility, width limits, and persistence. Agent views
include conversation messages, activity, composer, usage and approval views.
Workspace and settings views accept content and actions; the host does not
supply CSS classes or inline styles. Override semantic theme tokens rather than
individual component appearance.

Colors have defaults. Hosts can override the theme through CSS variables such
as `--background`, `--foreground`, `--primary`, `--muted`, and `--ring`.
The shared surface tokens (`--edge-highlight`, `--edge-shadow`,
`--elevation-inset`, and `--elevation-floating`) define subtle input and overlay
depth. Bordered buttons, select triggers and resource list items share a
continuous one-pixel gradient edge with a solid fill, painted in separate
background layers without an overlapping border. The edge flattens when
pressed without surface shadows, scaling or translation. The four `--brand-*` color tokens drive the one-pixel
workspace header and rotating composer focus spectrum. The composer fades its
spectrum in and out without changing its geometry; ordinary inputs use a
single solid focus border. Motion durations are shared via `--motion-*` tokens.
Spectrum motion is continuous while visible or focused and is independent of
the OS reduced-motion preference. Forced-color mode retains a system-color
focus indicator.

The package also exposes text helpers at `coding-agent-ui/text` and Markdown
text extraction at `coding-agent-ui/markdown-text`.
Use `revealMarkdownMatch(scrollPanel, messageElement, query)` to reveal a match
inside a mounted `MessageMarkdown` view. Call the returned cleanup function
before revealing the next match or discarding the view.

From the repository root, `npm run build -w coding-agent-ui` emits JavaScript
and declarations. `npm pack -w coding-agent-ui` builds a tarball for local
consumption. The package is not published to a registry.

## Internal boundaries and tests

- `src/ui` contains generic controls, layout, content rendering, workspace
  views and supporting utilities. It does not depend on coding-agent views.
- `src/agent` contains conversation, composer, activity, approval, changes
  and usage views. Each feature imports other features through their public
  index. The package's existing root, text and Markdown text entry points
  remain the consumer interface.

Run `npm run test -w coding-agent-ui` for unit and component tests.
Pure tests use Vitest's Node environment; interactive components use React
Testing Library and jsdom. Real layout, pointer capture, scrolling and
cross-feature behavior are covered by the existing xi-web Playwright suite.
Prefer the cheapest test that can establish the required behavior and avoid
duplicating component scenarios in browser tests.

The adapted shadcn controls retain their [original notice](LICENSE-shadcn.md).
