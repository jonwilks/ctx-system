This thread is new. Before other work, from the user's first message:
1. If the thread has a ticket, get its text first: use a Jira tool if you have one, otherwise ask the user to paste it.
2. Write the Goal section of THREAD.md.
3. Pick labels from "Labels available" below and run: ctx label add repo:<name> domain:<name> kind:<name>
   Use only labels from the list. None or a few is fine. If one is missing, ask the user; on a yes run: ctx label new <type>:<name> "<one-line description>"
4. Read the entry pages that command prints.
