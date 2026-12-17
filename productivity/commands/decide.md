---
description: Walk through every open question or decision in tabbed question rounds, in Simplified Technical English, with pros and cons per option, then run the action each pick names. Offer it, without running it, when 3 or more independent questions are open; run it only when the user asks
argument-hint: [optional: topic to limit the questions to]
---

Walk the user through each open question and decision in tabbed rounds of up to 4. Then carry out the actions the picks approve.

## Collect

1. List every question you still need answered and every decision you need the user to make. Include items from earlier in this session. Limit the list to `$ARGUMENTS` when it is not empty.
2. Drop an item when the code or the request already answers it. Keep every decision the user asked to make, unless a later answer makes it moot (see step 6 of "Present each round"). Use a default only for a choice the user delegated, and state it in the final list.
3. Split the items into rounds of at most 4. Put items that do not depend on each other in the same round. Put an item whose options depend on another answer in a later round.
4. Tell the user how many items remain. Do not show the whole list.

## Present each round

Ask one round per `AskUserQuestion` call. The tool shows one tab per question and a Submit tab. The user answers the round in one pass. If the tool is not available, list the items as text and run no action.

1. Put the context the user needs in each `question` text, so the dialog stands on its own. Define each technical term the first time you use it. A short paragraph before the call may repeat it.
2. Put each item in one entry of `questions`. Set `question` to one or two sentences that end with a question mark. Set `header` to a label of 12 characters or fewer, such as `Busy mode`.
3. Offer 2 to 4 options per question. Keep each `label` to 5 words or fewer. Put one line of pros and one line of cons in its `description`. When a pick starts an action, name the action and its target in the label. Example: `File issue in <repo>`. The pick approves only that action. Do not add an "Other" option; the tool adds a free-text entry.
4. Mark your recommended option: put it first, end its label with `(Recommended)`, and state the reason in its description. Recommend the clean, testable, sound option, even when it costs more work. Offer a cheaper option only as a labeled trade-off. Recommend no option that commits, pushes, posts, merges or deletes, unless the user asked for it.
5. Set `multiSelect` to `true` only when the options do not exclude each other.
6. Wait for the answers. Drop each queued item that an answer makes moot, and mark it not applicable. Ask an unanswered item again in the next round. Do not use a default for it. Then go to the next round.
7. If the user cancels a round, stop. List the decisions made so far and run no action.

## Writing rules (Simplified Technical English)

- Write sentences of 20 words or fewer. One idea per sentence.
- Use active voice and present tense. Say "The service rejects the request", not "The request is rejected".
- Use simple, common words. Keep articles ("the", "a"). Use the same word for the same thing every time.
- Give each option a short, plain name. No code names, no abbreviations the user has not seen.
- Put each pro and each con in its own short line. No long paragraphs.
- Do not use filler, praise, or hedges. Do not repeat the question back.

## After the last item

1. List each decision in one line: the item, the pick, and the reason in a few words. List each dropped item as not applicable. For an item that an answer made moot, name that answer.
2. Carry out each decision whose picked option or free-text answer names an action. Examples: edit a file, run a test, file an issue. The answer approves that action and nothing more.
3. A default approves no action. A free-text answer approves only an action that the text states. Ask before any step that the option did not name. This includes each commit, push, post, merge and delete.
4. Do not run an action that a later answer contradicts. List it as not applicable.
5. If an action fails, stop, report the error, and ask before you continue.
6. Report the outcome of each action in one line. A decision with no action needs no report line. End with one line that starts with `Next:` and names the next step for the user. Do not describe this command's own rules.
