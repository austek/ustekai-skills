# TypeScript and React review checklist

For reviewing a diff. Skip formatting, import order and anything the type checker or linters report. Repo rules win.
Summary: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Adds `as any`, `as unknown as` or `!` | A check cannot narrow the type instead, and no runtime value breaks the claim | Important |
| Reads API, storage, URL or message data | Untrusted data is validated at runtime against the real contract; a type alone does not count | Important |
| Branches on a union | A new variant cannot fall through silently | Important |
| Adds an effect with a listener, timer, request or subscription | It cleans up, and a stale response cannot win | Important |
| Adds a callback or effect with dependencies | It does not read stale values | Important |
| Stores state derived from props or state | It is computed instead, or cannot drift | Suggestion |
| Renders a list | Keys are stable across reorder, insert and delete | Important |
| Passes a child to a tooltip, popover or transition | The child accepts a ref and props; a fragment does not | Important |
| Fetches data | Loading, error and empty states exist, and the query key covers every input | Important |
| Mutates data | Affected queries are invalidated, and a double submit is safe | Important |
| Handles click, key or pointer events | The keys the control's role expects match click (button: Enter and Space; link: Enter only); assistive technology usually sends only `click` | Critical |
| Uses `onDoubleClick`, bubbling or `preventDefault` | The other handlers that also fire do the right thing | Important |
| Adds a key handler to a native button or link | The action does not fire twice | Important |
| Removes or swaps the focused element | Focus moves to a sensible place | Important |
| Sets a role or accessible name | It is right in the rendered DOM, including what the library adds | Important |
| Handles Escape or Tab | Focus is not trapped and the parent is not dismissed by surprise | Important |
| Uses `dangerouslySetInnerHTML` or builds a URL from input | The input cannot inject markup or a `javascript:` URL | Critical |
