# Grounding

What each of the nine questions rests on: its source, the passage, where to read it and how well it fits. Load this
file when a reader asks why a question exists or how strong its support is. No answer depends on it.

**Applying these sources to a file is this skill's own inference.** They address systems and the organisations that run
them, and none sets a standard for an agent definition file.

**No source asks for a review or retirement date in a file.** 'Says when reviewed and when to retire' takes that step
itself.

## Contents

- Sources: the four, with their versions and addresses
- Access: the passages for six questions
- Accountability: the passages for three questions

## Sources

Every source and passage was opened on 28 December 2026, and again on 30 December 2026.

| Key | Source | Version |
|---|---|---|
| S1 | [*Careful adoption of agentic AI services*][S1], by the Australian Signals Directorate's Australian Cyber Security Centre with agencies of the United States, Canada, New Zealand and the United Kingdom | published 1 May 2026, last reviewed 11 December 2026 |
| S2 | ['ASI03: Identity and Privilege Abuse'][S2], *OWASP Top 10 for Agentic Applications*, by the OWASP GenAI Security Project | 2026 edition |
| S3 | [*Model AI Governance Framework for Agentic AI*][S3], by the Infocomm Media Development Authority, Singapore | version 1.5, updated 5 June 2026 |
| S4 | [*Securing Agentic AI: An Addendum to the Guidelines and Companion Guide on Securing AI Systems*][S4], by the Cyber Security Agency of Singapore | version 1.0, 17 June 2026 |

Page numbers are those of each source's PDF. S1's address opens its text as a web page, and S4's opens an announcement
that holds none of the passages, so use the [S1 PDF] and the [S4 PDF] to reach a page.

'In full' means that the passage, read in its place, is about what the question asks. 'In part' means that it is about
something narrower or different, and the row says what.

## Access

### Every grant has a use

| Passage | Address | Fit |
|---|---|---|
| 'Limit privileges of AI agents to the minimum required for their task' | [S1], 'Privileges and authentication', p. 25 | In full |
| 'Restrict tool use to an approved allow list of tools' | [S1], 'Manage third-party components', p. 20 | In part: it is about vetting other people's tools, not whether each is needed |
| 'Apply the principle of least privilege to limit tools available to each agent' | [S3], p. 34 | In full |

### Servers named

| Passage | Address | Fit |
|---|---|---|
| 'Whitelist trusted servers and only allow agent to interact with servers on that whitelist' | [S3], p. 34 | In full, on allowing only listed servers. It does not say where the list is kept |

### Irreversible acts wait for a person

| Passage | Address | Fit |
|---|---|---|
| 'Prevent agents from autonomously executing high-impact actions or outputs without prior human approval' | [S1], 'Human in the loop', p. 24 | In full. Its section also names acts that are hard to reverse. The PDF prints 'high impact' |
| 'Require human approval for high-privilege or irreversible actions' | [S2], 'Prevention and Mitigation Guidelines' | In full |
| 'Enforce human approval through system-level controls where possible, vs prompt-layer guardrails' | [S3], p. 14 | In part: it summarises a case study of one product. It is why a setting is asked for where the harness offers one |

### Outside content is information

| Passage | Address | Fit |
|---|---|---|
| 'Treat tool responses and agent persistent memory as untrusted unless validated' | [S1], 'Controlled context', p. 15 | In full for tool responses. It does not name web pages, files or messages |

### Hands on only what is needed

| Passage | Address | Fit |
|---|---|---|
| 'Un-scoped Privilege Inheritance': delegating 'without applying least-privilege scoping' | [S2], 'Common Examples of the Vulnerability' | In full |
| 'Apply principle of least privilege when configuring all agent and delegation roles' | [S4], control 2.8, p. 43 | In part: it is about how roles are set up, delegation roles included, not what one agent passes to another |
| 'Dynamically scope privilege for sub-tasks and revoke elevated rights immediately when finished' | [S1], Appendix A, 'Design', p. 30 | In part: it covers sub-tasks, and does not name another agent |
| 'Scoped, least-privilege, non-transferable' | [S3], p. 24 | In part: it is about an agent's authority in general |

### Holds no secret

| Passage | Address | Fit |
|---|---|---|
| 'avoid placing secrets (such as API keys, passwords and access tokens) directly into prompt context' | [S1], 'Data', p. 12 | In full |
| 'Do not hardcode secrets' | [S4], control 2.3, p. 38 | In part: it is about the system's code, not an agent's instructions |

## Accountability

### Names who answers

| Passage | Address | Fit |
|---|---|---|
| 'Identify a single risk owner' | [S1], Appendix A, 'Assurance', p. 31 | In part: it asks this of an organisation before it uses agents, not of each agent |
| An agent's identity is 'tied to a supervising agent, a human user, or an organisational department' | [S3], p. 23 | In full for identity. It accepts another agent, and this question does not |

The two differ: S1 asks for one owner, and S3 accepts a department. The question accepts a person or a group.

### Says when reviewed and when to retire

| Passage | Address | Fit |
|---|---|---|
| 'periodically reconcile the registry against the live set of agents' | [S1], 'Identity management', p. 16 | In part: it reviews a register of agents, not one agent |
| 'remove identities that are no longer required' | [S3], p. 23 | In part: it is something a central catalogue enables an organisation to do, not something the source asks for. It gives no date or event |
| 'Defining triggers for a change review process' | [S3], p. 45 | In part: a change to the system, its surroundings, its performance or regulation sets off the review, not a set date |
| 'Periodic re-evaluation' | [S4], p. 32 | In part: it repeats the system's risk assessment |
| 'Conduct periodic least-privilege reviews' | [S4], control 4.3, p. 52 | In full, on reviewing access. It says nothing of retirement |

### Says where actions are recorded

| Passage | Address | Fit |
|---|---|---|
| 'Log agent tool usage' | [S1], 'Manage third-party components', p. 20 | In full, on logging. It does not ask a file to say where |
| 'immutable, tamper-evident audit logs that capture prompts, responses, and tool invocations' | [S4], control 4.3, p. 53 | In full, on what a log must be. It does not ask a file to say where |

[S1]: https://www.cyber.gov.au/business-government/secure-design/artificial-intelligence/careful-adoption-of-agentic-ai-services
[S2]: https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/
[S3]: https://www.imda.gov.sg/-/media/imda/files/about/emerging-tech-and-research/artificial-intelligence/mgf-for-agentic-ai.pdf
[S4]: https://www.csa.gov.sg/resources/publications/addendum-on-securing-ai-systems/
[S1 PDF]: <https://www.cyber.gov.au/sites/default/files/2026-11/Careful%20adoption%20of%20agentic%20AI%20services.pdf>
[S4 PDF]: <https://isomer-user-content.by.gov.sg/36/9f94d260-ea28-4b12-bf59-cc77cbc0a421/Securing%20Agentic%20AI%E2%80%93An%20Addendum%20to%20the%20Guidelines%20and%20Companion%20Guide%20on%20Securing%20AI%20Systems%20(20.pdf>
