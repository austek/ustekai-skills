---
description: Walk through every open question or decision in tabbed question rounds, in Simplified Technical English, with pros and cons per option. Offer it, without running it, when 3 or more independent questions are open; run it only when the user asks
argument-hint: [optional: topic to limit the questions to]
---

Walk the user through each open question and decision in tabbed rounds of up to 4.

## Collect

1. List every question you still need answered and every decision you need the user to make. Include items from earlier in this session. Limit the list to `$ARGUMENTS` when it is not empty.
2. Drop an item when the code or the request already answers it. Keep every decision the user asked to make, unless a later answer makes it moot (see step 6 of "Present each round"). Use a default only for a choice the user delegated, and state it in the final list.
3. Split the items into rounds of at most 4. Put items that do not depend on each other in the same round. Put an item whose options depend on another answer in a later round.
4. Tell the user how many items remain. Do not show the whole list.

## Present each round

Ask one round per `AskUserQuestion` call. The tool shows one tab per question and a final Submit tab, so the user answers the round in one pass.

1. Put the context the user needs in each `question` text, so the dialog stands on its own. Define each technical term the first time you use it. A short paragraph before the call may repeat it.
2. Put each item in one entry of `questions`. Set `question` to one or two sentences that end with a question mark. Set `header` to a label of 12 characters or fewer, such as `Busy mode`.
3. Offer 2 to 4 options per question. Give each option a short `label`. Put one line of pros and one line of cons in its `description`. Do not add an "Other" option; the tool adds a free-text entry.
4. Mark your recommended option: put it first, end its label with `(Recommended)`, and state the reason in its description. Recommend the clean, testable, sound option, even when it costs more work. Offer a cheaper option only as a labeled trade-off.
5. Set `multiSelect` to `true` only when the options do not exclude each other.
6. Wait for the answers. Drop each queued item that an answer makes moot, and mark it not applicable. Then go to the next round.

## Writing rules (Simplified Technical English)

- Write sentences of 20 words or fewer. One idea per sentence.
- Use active voice and present tense. Say "The service rejects the request", not "The request is rejected".
- Use simple, common words. Keep articles ("the", "a"). Use the same word for the same thing every time.
- Give each option a short, plain name. No code names, no abbreviations the user has not seen.
- Put each pro and each con in its own short line. No long paragraphs.
- Do not use filler, praise, or hedges. Do not repeat the question back.

## After the last item

1. List each decision in one line: the item, the choice, and the reason in a few words. List each dropped item as not applicable. For an item that an answer made moot, name that answer.
2. Stop. Do not change files or start work in this command. The user tells the session when to continue.
