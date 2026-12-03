// -------------------------------------------------------------------
// Imports & Setup
// -------------------------------------------------------------------
#import "../style.typ": template

// Small subtitle showing when something was done
#let time_context(body) = {
  set text(font: "Arial", size: 10pt, fill: rgb("444444"))
  body
}

#let todo(body) = {
  highlight(fill: yellow, [_TODO_: #body])
}

#show: template.with(
  label: "Process Journal",
)

// -------------------------------------------------------------------
// Content
// -------------------------------------------------------------------

= Spec and Tech Stack

#time_context[14.05.2026 -- 17.05.2026]

== Functional Specification

Firstly, a more explicit definition of what it is that the project should actually achieve
would greatly aid in finding a suitable tech stack for the orchestration platform. As
such, I have made a high-level set of criteria that should roughly be matched by the final
product in order to ensure a more suited choice of tools:

The "company" will use three levels of management, with the highest one constituting a
single agent, acting like the "CEO" of the company. This is the only agent that the user
will directly interact with. Other tasks will be distributed internally by the CEO to
2#super[nd]-Level managers, which in turn assign the actual coding / testing / design
tasks to the worker agents. A possible org chart can be seen in @org-chart.

#figure(
  kind: image,
  image("attachments/1 - org chart.svg", width: 70%),
  caption: [Org chart showcasing a potential structure of the "company".],
)<org-chart>

== Technical Specification Considerations

While it is too early to be able to design a full tech spec, there are some aspects of the
project that can be defined with a high degree of certainty already:

+ The *location of the inference* should be interchangeable without requiring fundamental
  changes to the source code. This means that inference should be able to run locally
  (e.g. Ollama server) or in the cloud (e.g. Anthropic, OpenAI or through OpenRouter).
  LiteLLM makes this easier by providing a unified OpenAI-compatible API for each of those
  back ends, making them much more easily interchangeable.
+ *Tool calls* that access or modify the system should be properly vetted before
  execution, potentially also requiring human intervention before executing something like
  a shell script. This would need to be integrated into the notification / communication
  system, along with deterministic guidelines that determine the severity of a command.
+ Since the user interacts with the highest-level node (the "CEO"), a *chat function*
  should suffice. This could be implemented as a Telegram bot for ease of use and
  integration with notifications and an app that is likely already present on the users'
  phone.

= Setup & Tool Familiarity

#time_context[14.05.2026 -- 17.05.2026]

I've set up a repository on Codeberg with a mirror on GitHub for visibility. I've also set
up a project directory with the necessary dependencies, virtual environment etc. (using
#link("https://docs.astral.sh/uv/")[`uv`] to simplify recreating the development
environment on other machines) #link("https://docs.astral.sh/ruff/")[Ruff] acts as a
linter / formatter to ensure consistent, readable formatting and reduce diff size,
#link("https://docs.basedpyright.com/latest/")[Basedpyright] provides the LSP
functionality.

With the development environment and repositories ready, I can get to know the tools
(specifically LiteLLM and Pydantic) better. I haven't worked with either of them before,
but I had previously heard of them and they seemed suited to my needs upon checking the
respective documentation pages. To familiarise myself with the libraries, I'm using my
preexisting dockerised Ollama server on my desktop as a local testing ground to avoid
using tokens on a paid plan with a cloud provider.

I will get to know LiteLLM and Pydantic through little testing programs which I will not
commit to the repository as they are not part of the final product in any way. They will
mostly constitute small programs testing specific functionality of the components allowing
me to get to know the different functions in isolation first, saving time on documentation
and debugging later.

= Python Implementation

#time_context[14.05.2026 -- 17.05.2026]

Agents should function as interchangeable and scalable nodes (as denoted in the org chart
above) so that their actions/interactions can easily be isolated, documented and traced.
As such, an agent will be implemented using a Python `class` to hold attributes such as
context, system prompt or capabilities as well as handle tool calls, communication with
other agents etc.

Interactions with other agents or the environment (e.g. via tool calls) should be properly
validated to ensure that no malformed input reaches places it shouldn't. This can be
achieved using #link("https://github.com/pydantic/pydantic")[Pydantic] for data validation
that doesn't need any extra steps, just pure python. Pydantic models can also be passed to
the structured output parameter of LiteLLM to ensure the output follows a specific schema.

= System Design and User Workflow

#time_context[27.06.2026]

I should anticipate the needs of the user when interacting with the AI system and build
the orchestration system around intuitive interactions from the ground up. This ensures
that the user has the right level of involvement in the development process of the
product, shortening the time and effort spent between idea and finished product. Axel
Ritterhaus's course on Udemy @Rittershaus_DesignCourse has helped me refine the ideas and
steps, even if I don't use AI for it, as it still provides a good reference for the
process of getting to a viable product.

== User expectations

The user should experience as little friction as possible. The agents should work on their
own for the most part, batching questions so that the user is not constantly pinged for
attention. Development, planning and other phases should continue autonomously for as long
as possible until user interaction is necessary. When that is the case, a form-like
questionnaire should be presented to the user so that the agents get the answers to the
exact questions they need and the user doesn't have to spend much time. For every
question, the user should also be presented with 2-3 sensible suggestions of varying
scope, allowing the user to select pre-made answers or at least provide pointers for the
possible direction of the custom answer.

= Research & Experiments

#time_context[Summer holidays -- Weeks 1 & 2]

I've spent quite some time experimenting with LiteLLM, Pydantic AI and the tool calling
abilities and structured output quality of various models. I've familiarised myself with
the frameworks I'm using to a degree where I can start to work on something actually
useful. Furthermore, I'm narrowing down the scope in terms of the capabilities of the AI
agents as well as the level of interaction the end user must see. An unexpected snippet of
information I stumbled upon was GDPR Article 7 @GDPR7, which defines how / to what extent
the user must be informed of the usage of personal data. As autonomous AI systems such as
the one I'm aiming to develop do need quite a lot of access to their environment, the user
must be informed of the potential that these agents have to access files within their
operating limits. While this could be mitigated using methods such as sandboxing, that
would be beyond the scope of this project. Additionally, the usefulness of these agent
systems tends to quickly decrease with sandboxing efforts (at least in my experience).

= Implementation Planning

#time_context[Summer holidays -- Week 3]

== Inter-Agent Communication Protocol Selection

A vital component of any multi-agent-system (MAS) is the communication layer between the
AI agents. For this, there are several established protocols that enable efficient and
secure communication. After seeing what other people have said on the structure @Duan_A2A
and security @Louck_Security compared across different communication protocols, I have
decided to use Google's Agent2Agent (A2A) protocol @Google_A2A for this project, as it is
well-defined, provides support for structured management of agents (e.g. using Agent Cards
@AgentCard) and it seems suited to the suite of libraries I'm currently using from a
compatibility perspective. It also plays well with heterogeneous pools of AI agents
(agents are hosted in different places with different tool sets, capabilities etc.), as
will most likely be the case in this project.

== Revision of Inter-Agent Communication System

After some more research, it has become apparent that I didn't necessarily need the A2A
protocol afterall. The specific purpose of the A2A protocol is to bridge gaps made by e.g.
language barriers (if one agent is in golang, the other in python) or infrastructure
(agents are hosted on different servers). Because I make all agents myself, they can use
Pydantic AI's shared context pool and directly call each other in code. This avoids the
overhead of HTTP for communication, serialising context for transfer via JSON as well as
the FastAPI server that would have served the required elements for the A2A protocol, such
as the AgentCards.

As such, I will keep in mind the possibility of using A2A to facilitate the use of
off-site agents, but will continue using local, direct communication in the initial system
architecture.

== Tool Implementation

Since I'm not using the A2A protocol at this stage, all agent logic will be managed
using the Pydantic AI library. A LiteLLM proxy server will handle the actual request
routing, as defined in the following sub-chapters.

=== Inference Management

A LiteLLM Proxy Server will be used to manage the location of inference, fallback models
as well as basic model settings. It acts as a router between the API call from the app and
the API call to the actual inference provider. By sitting at this important point where
all the information passes through, it can track token usage, costs and API errors in a
unified way. Using a standalone proxy server also improves the clarity of the python code,
with all requests going to the same place via an OpenAI API endpoint. This removes the
need for the `LiteLLM` library in python code, allowing Pydantic AI to talk to a single
OpenAI API endpoint serving all the models available.

This system also simplifies project dependencies in the sense that I don't need the
#link("https://github.com/mochow13/pydantic-ai-litellm/")[#box[`pydantic-ai-litellm`]]
package that I previously used to bridge the gap between the LiteLLM SDK and the Pydantic
AI library anymore.

Using this setup, the full process from the initialisation to an agent response would look
as following:

+ Initialisation of an `OpenAIModel` using Pydantic AI with the LiteLLM Proxy server as
  the provider.

+ Initialisation of a Pydantic AI `Agent` using the `OpenAIModel` created above and any
  system prompts, tool capabilities or other settings required by the agent.
  #footnote[Note that model-specific settings such as Temperature or Top-K will be defined
    by Pydantic as well, so that different agents can use the same LLM with different
    settings.]

+ Request to the agent is sent (e.g. by the user).

+ Pydantic AI routes the request to the LiteLLM proxy server, using the `model_name` set
  in `OpenAIModel`.

+ LiteLLM proxy server logs the token usage, costs etc. and routes the request to the
  configured inference provider.

+ Should the need arise, the LiteLLM proxy server handles model fallback or retries.

+ The LiteLLM proxy server returns the result to Pydantic AI.

+ The model output can now be returned to the user, parsed by the program etc.

=== Agent Definitions

Pydantic AI will be used to create the agent, supply them with tools and manage structured
output, validation etc. Pydantic has the added benefit of very strong and efficient type
checking and validation, while requiring virtually no extra effort. As such, elements like
tool call schemas, structured output classes and API calls / responses can be directly
validated as soon as they are created / populated, avoiding errors further down the line,
when tokens have potentiallly already been generated, resulting in extra costs for the end
user as well as unneccesary time and resources spent on the server side.

=== Inter-Agent Communication

Agents will be able to call each other like any other tool, passing context via Pydantic
AI's `RunContext` class. This removes the need to serialise conversation history and
allows even for passing things like database connections between tool calls. The
abstraction of agent prompts behind tool calls allows for easy switching out of tool
logic. As such, a simple `get_weather()` tool employing a single API call could be
exchanged with five agents aggregating different information sources; as long as the
output schema remains unchanged, the tool caller will not see any difference.

== LiteLLM Proxy Server Setup

To set up the LiteLLM Proxy Server, I have deployed their
#link("https://docs.litellm.ai/docs/proxy/docker_quick_start")[Docker container] on a
preexisting Raspberry Pi 5 that houses various other personal projects and services. I
have pointed the reverse proxy to the corresponding port via the URL
#box[`https://litellm.sparleanu.net`], which is accessible in our home network as well as
for devices connected to the family Tailscale network via custom TechnitiumDNS routing
logic. The networking side of things will not be included in the repository (or the paper
for that matter) as it varies from implementation to implementation and is not something
the project directly depends on. If need be, the proxy server could also be hosted
directly on the client device, though that would come with additional overhead.

This setup lets the user provision an API key via the LiteLLM user interface and link any
services that they have subscriptions / API keys / accounts for so that the app can query
the available LLMs to use as models for the agents. Calls to the LLMs are then made via
the OpenAI API endpoint provided by LiteLLM.


= Implementation of Agents

#time_context[Summer holidays -- Week 4]

After much planning, I have finally implemented the first steps towards my project goal. I
have finished setting up the LiteLLM proxy server and have a functioning testing program
in which an agent gets initialised using the OpenAI API endpoint LiteLLM provides. The
agent is equipped with a tool that calls a sub-agent, which in turn is equipped with an
information gathering tool that produces a deterministic output.

== First Agent Loop

More concretely, the example situation I have set up is the following:

- A storyteller agent is tasked with writing a story containing precise meteorological
  measurements and is given access to a function with the signature
  `ask_weather_agent(question: str) -> str`.
- A weather agent is tasked with providing accurate (fictional) measurements for the
  location requested by the caller. It doesn't know that it's another agent that supplies
  the request. The weather agent has access to the `get_weather(location: str) -> str`
  tool.

The element of the "precise meteorological measurements" was chosen so that the
storyteller agent must include specific, verifiable information in its output and doesn't
skip asking the weather agent due to it hallucinating weather conditions. Furthermore, the
precise tool otuput is printed to the console so that the meteorological conditions in the
story can be cross-checked for compliance with what the tool outputted.

== Proxy Server Diagnostics

As all requests are routed via the LiteLLM proxy server, requests can be closely followed
to trace tool calls, agents deferring tasks, costs etc. Using the logging functionality
built into the LiteLLM proxy server, I can see a per-request table of LLM calls, their
content as well as the LLM or tool response. This grants great insight into where prompts
may be optimised, which information actually gets passed on and which tasks take the most
time. Naturally, it's not ideal to save all interactions on the server (neither from a
privacy perspective, nor considering the compute / space overhead). Nevertheless, it
serves as a very helpful diagnostics tool when analysing request traces.

== Reliability Considerations

So far, these experiments have been done with Google's Gemma 4 model (dense; 31b
parametres; hosted on Ollama Cloud) due to its speed, tool calling capabilities and cheap
nature on cloud providers. Next steps would be to check the reliability across multiple
tool calling tasks and different models so that any further harness elements can be
refined before their first implementation, resulting in more efficient token usage. I have
read an interesting blog post @ByteByteGo_HarnessOptimisation that details how OpenAI
improves the efficiency of agentic AI tasks for OpenAI Codex. Some of these methods can't
be influenced by the client application due to required access to the inference
infrastructure directly, but other ideas could be implemented -- at least partially -- in
this project as well.

= Project Name

#time_context[Summer holidays -- Week 5]

I haven't done much this week, but I had a thought on the name of the system. I think
_"Algonaut"_ would be a good fit. The name is a play on the
#link("https://en.wikipedia.org/wiki/Argonauts")[Argonauts] of Greek mythology, which were
a group of specialists recruited by Jason to achieve a goal that would be impossible for a
single person. This mirrors the intended architecture of this project: A "vessel" (the
company) led by a "main hero" (the manager node) coordinating multiple specialised
characters (the worker nodes) that each exhibit a specific skill- and toolset.

Beyond the thematic fit, a clear name is useful for keeping the codebase clean. As the
project grows and custom classes, functions, helpers and other wrapper-like
implementations enter the namespace, a consistent naming convention/prefix will help keep
self-implemented logic clearly distinguishable from third-party library components.

= File-based Proxy Server Configuration

Until now, the proxy server was configured using the web UI to e.g. add models. While this
is more user-friendly (and the option for that still exists in the `docker-compose.yml`
file), defining settings, models etc. in a file improves the structure of the setup. I
have revised the compose file and I have moved the model definitons to the
`data/config.yaml` file, which also contains instructions on how to set it up. This also
lets me set flags such as `drop_params`, which means that parametres unsupported by the
inference provider will be ignored (see below). I have also updated the documentation in
the proxy server directory to reflect these changes.

= First Agent Workflow

#time_context[Summar holidays -- Week 6]

I've implemented the first agent loop that actually does something more useful than
demonstrate function calling abilities. It's an orchestrator class that manages a debate
between two agents on any topic. The implementation that stands now is a framework that I
will keep using, as I've now implemented my own `Algonaut` class that wraps a Pydantic AI
`Agent` and adds things such as automatic history management, retry handling fallback to
"smarter" models, model reference caching and a cached class-level provider to mimise the
amount of cocnnections that have to get created on each run. I've spent quite a bit of
time on learning the intricacies of python type checking, since Pydantic heavily relies on
type hints to infer structured output schemas, tool descriptions, function signatures etc.
This means that I had to implement the generic types (which was a completely new topic to
me) that Pydantic expects so that the `Algonaut` class behaves the way a correctly formed
`pydantic_ai.Agent` would, just with the added custom features.

== Retry Loop

The largest addition to the existing features of Pydantic AI's `Agent` class is the
expansion of the retry loop to include the escalation to more capable models should the
currently selected LLM surpass the configured threshold of failed outputs. This means that
a cheap instance of `gemma4:31b` (a small, self-hosted open weights model) could
consecutively fail to call a tool with correctly formed arguments three times, so the
`Algonaut` class automatically upgrades the request to `deepseek-v4-pro:preview` (large
reasoning model hosted in the cloud). The models can be configured on a per-Algonaut basis
by simply using their name as registered in the LiteLLM proxy server. This fallback
"ladder" extends to an arbitrary number of LLMs and it doesn't matter if their inference
provider differs, since all requests are router through the LiteLLM proxy server first.
The proxy server is also configured to drop any additional model settings unsupported by
the inference provider, as the alternative would simply be throwing an HTTP error. This
approach was chosen because the model settings with varying support across providers
usually aren't vital to the content of the request itself.

= Project Structure Revision

As the project has grown a bit convoluted, I've decided to adopt the "src layout"
@UserGuide_srcLayout so `uv` recognises the project as a package and imports work in a
much smoother way. I've updated the `pyproject.toml` to use uv's native build backend
@uv_BuildBackend. Now, `matura` is installed as a package so imports become e.g.
`matura.core.setup` and running a specific workflow can be done in a neatly standardised
way from the project root directory (same directory as the README) using a simple command
following the project structure:

```bash
uv run python -m matura.workflows.debate
```

= Tools

Now that the core structure of the project stands, I can move on to creating the tools the
agents have access to. The most important tools that would certainly need to be
implemented are:

- file system access (read & write)
- code/command execution (includes reading produced output)
- web search (documentation access)

I saw Pydantic AI includes a web search tool, however I'm not sure if it's suited to my
needs. I will consider the option of using that though.

== Security

For the interactions with the host system, the optimal approach would be to have some kind
of sandbox for the code and commands to run inside. While security is not a focus of this
project, sandboxing the LLM's shell calls would also aid in protecting my own dev
environment. I have seen projects that claim to be an LLM sandbox, but I haven't looked at
them too in-depth yet. I think I will set up the tool calls and system interactions first,
and see how/if I will implement the security measures afterwards.

== Implementation

I stumbled upon a publication on AI agents in finance and whether they can act as CFOs in
dynamic environments, planning long-range tasks and keeping a steady track @Han_CFOAgent.
While the results of the study didn't show a satisfactory status quo for AI agents in
finance, they did open-source the code used for the project @AgentCFORepo. The code there
seems quite nicely structured and well-documented, meaning I can fast-forward my
experimentation and iteration process by basing it upon the structure that has been
already tested by Han et al. They didn't use Pydantic AI as their base framework, but the
core concept, Pydantic models and logic remains similar.

Upon closer inspection, Pydantic AI already seems to have quite a useful system of basic
tools. This includes things like file access, command execution, chained tool calls to
avoid using multiple LLM requests for deterministic outputs etc. This certainly eases the
load on the python-specific implementation side of things and leaves more freedom (and
more importantly -- time) for higher-level things that would make this project different
from something like Claude Code or OpenCode. As such, I will use the tools exposed by the
Pydantic AI harness to avoid having to reinvent a more inefficient version of the wheel,
since the Pydantic tools already integrate nicely with my existing framework.

= Agent Orchestration

#time_context[23.08.2026]

As I'm now using the tooling provided by Pydantic AI in order to be able to relocate more
resources to the parts that are actually relevant, as opposed to creating a filesystem
sandbox myself (which would also be an interesting project, but it's not the primary
purpose of what I'm trying to achieve). As such, I can now look into higher-level
structures, the first and most important being teams.

== Teams

Since a company does more than simply churn out code, it would make sense to have a
hierarchical structure, similar to the one defined in @org-chart a long time ago. Now, I
can finally start to bring together the isolated `Algonaut` instances into a system that
manages communication and delegation of tasks in a more structured manner.

Each team will have one team lead, tasked with the communication with other teams and the
CEO as well as the assignment of tasks within the team that agent is leading.

=== Coding <coding-team>

The coding team may be structured as following:

*Tech Lead*
/ Tasks:
- Communication with other teams
- Task delegation within team
- Review of final per-task result

/ Tools:
- `ask_member()`: Synchronous question to team member demanding answer
- `send_to_member()`: Asynchronous request / task delegation to team member
- `broadcast_in_team()`: Like `send_to_member` but for the entire team
- `broadcast_in_company()`: Like `send_to_member` but for all other team leads
- `send_to_team()`: Like `send_to_member` but for interacting with another team lead
- Read-only file system access for deeper understanding of changes and structures

*Developer*
/ Tasks:
- Implementation of the actual code changes

/ Tools:
- Read/write access to file system
- Sandboxed shell execution
- Run tests _(to avoid back-and-forth with QA for simple test runs)_
- `ask_member()`
- `send_to_member()`

*Code Reviewer / QA*
/ Tasks:
- Find bugs
- Uncover edge cases
- Code quality assessment
- Run tests

/ Tools:
- Read-only file system access
- Diff tools
- Testing tools
- `request_change()`: Explain required changes one specific change at a time
- `ask_member()`
- `send_to_member()`

The flow of a request could look like this:

+ External request to team lead
+ Team lead breaks down/analyses the task
+ Assigns implementation to developer
+ Developer writes code (in sandbox)
+ Reviewer reports issues/bugs/edge cases
+ Developer fixes issues
+ Reviewer runs tests, confirms quality
+ Team lead summarises the result and passes it back to whoever sent the initial request

=== Market Research

A potential structure of the market research team:

*Research Lead*
/ Tasks:
- Receive question
- Delegate research tasks
- Write final report / respond to requests

/ Tools:
- Communication tools _(see @coding-team)_
- File system access#footnote[In separate directory sandbox from the code]

*Data Gatherer*
/ Tasks:
- Search for information on the provided topic
- Simply provide information, don't write any reports

/ Tools:
- Web search using DuckDuckGo
- News search
- Targeted API access _(e.g. something like Google Trends)_

*Data Analyst*
/ Tasks:
- Aggregate, process and summarise data
- Create charts/tables if required
- Write a structured report that can be delivered as-is

/ Tools:
- Python shell access using Pydantic AI's Code Mode @PydanticAI_CodeMode
- File system access

For the news sources of the data gatherer specifically, it may be useful to extend the web
search capabilities using something like #link("https://you.com/")[you.com], which already
filters and cleans the data in such a way that AI agents have an easier time digesting it.
I have to look into what the free tier supports, as I don't want to include any paid
dependencies into the project.

== Communication

As the workload and complexity of the project grows, the agents will need reliable ways to
send messages to each other without keeping every single interaction and tool call in the
agent's conversation history. As outlined above, this will result in multiple different
types of messages that each agent can send. The messages will differ in several points:

+ *execution type*: synchronous or asynchronous
+ *message receiver(s)*: tool call, another agent, or multiple agents
+ *severity*: block until answer received, continue processing but demand an answer, or
  simply send the request without requiring an answer

= Team implementation
#time_context[08.09.2026]

I'm working on a `Team` class that structures the way algonauts communicate. It uses the
message types outlined above to facilitate communication between agents. It looks pretty
promising and I'm excited to see things finally come together, but it's hard to trace the
specific steps a message takes just by looking at the LiteLLM call logs. This is because
the call logs are ordered sequentially by the time they were called, meaning that all
conversation threads converge into one unstructured log. As I work on the `Team`
implementation, I may implement viewable transcripts for each agent so debugging is
easier. As an example, it currently seems that some messages are consumend twice by the
agent, resulting in unpredictable behaviour when it gets the same request twice but
decides to do something different both times.

#time_context[19.09.2026]

I have spent quite some time on a convoluted system of messages being sent synchronously,
then asynchronously, with the harness keeping track of all kinds of transcripts etc. but I
have come to realise that this problem has already been solved: E-Mail. I don't really
need much more than basic mail-like functionality, allowing agents to have different
conversation threads that don't need to be in context all at the same time. As such, I
have completely revised the way communication -- and really the entire concept of teams --
work. So here we go again, from the beginning, outlining precisely how things will work:

A Team consists of several Algonauts operating under a team lead. While the Algonauts have
their specific tasks, the team lead is tasked with general management and communication
with other teams. While the individual Algonauts do have the option of messaging Algonauts
in other teams directly, such behaviour should be restricted to operations already vetted
by the team lead in order to reduce chatter and token usage. Communication is _only_
mail-based, as detailed in @comm-sys.

== Registry

Each Algonaut will be registered in a searchable registry so that members can look for
other members by their team or description. Each agent has an ID in the format of
`name@team` as well as a short job description. Any Algonaut can call the registry tool to
receive information on the Algonauts it can contact.

== Communication System<comm-sys>


In short, every agent has a `send_mail()` tool and can reference the recipient using
`name@team`. Each new thread creates a new JSON file with the conversation history that
the agent can see using a `check_inbox()` tool, as well as an `load_thread()` and an
`unload_thread()` tool so the LLM can manage its own context window.

=== Message Structure

The agent will have to supply the following information when sending a message, and
_either_ the conversation ID _or_ a subject must be specified by the agent:

- receiver _(using `name@team` notation)_
- thread ID _(optional; to reply to existing threads)_
- subject
- content

The following information is automatically applied by the `send_mail()` function:

- sender
- timestamp

=== Persistence

For persistence upon terminating the program or unloading a thread from context, a simple
file-based approach should suffice, though a database would probably be much fancier and
likely better suited for performance-oriented tasks. However, I don't think I will
implement it since it would take quite some time to grow accustomed to the best practices
surrounding the handling of such content streams when using a database. Using files, the
following simple file structure is possible:

#figure(
  caption: "File structure for agent communication system",
  kind: image,
  supplement: "Fig.",
)[
  ```
  threads
  ├── team1
  │   ├── algonaut1
  │   │   └── thread1.json
  │   └── algonaut2
  │       ├── thread1.json
  │       └── thread2.json
  └── team2
      └── algonaut1
          └── thread1.json
  ```
]

=== Implementation Difficulties

#time_context[05.10.2026]

There are several small hurdles along the way, especially regarding information that needs
to live in multiple places at the same time. Currently, the system of creating and
handling new threads poses the greatest difficulties, as IDs can't be duplicated (this
issue has been easily resolved), but also the same thread can't have two different IDs for
different agents. More concretely, this is what currently happens when an agent sends a
message that creates a new thread:

1. the receiver's inbox creates a new thread with a new ID for the message
2. the sender's inbox reads what ID was assigned to the message in the receiver's inbox
3. the new ID is assigned as the `thread_id` of the message
4. the message with the newly set `thread_id` is passed to the inbox of the sender
5. the sender's inbox sees the thread ID and tries to fetch the thread with that ID
6. since it's a message that initiates a new thread, no thread is found and it throws an
  error

I have now made it so that the `add_message` function returns the `Thread` that was
(potentially) created due to the new message, but this is a very fragile approach and
still doesn't work. What I would need is for the `add_message` function to assign the
correct ID to the message before passing it on to both inboxes, or for the inboxes to hold
references to the same `Thread` object so that when the message ID in one of the inboxes
is updated, it reflects in the other inbox as well.

#time_context[08.10.2026]

I have solved the issue by making the `Inbox.add_message` function idempotent. Now, the
same message can't be duplicated inside of the same thread, so I can "add it twice", once
for the sender and once for the recipient. This makes sure that no IDs need to be passed
around and re-created in a way that would be very prone to errors. I also took this as a
good time to write the first comprehensive unit testing suite this project has seen, since
there are multiple moving parts in the communication system that each need to perform
their own checks and validation. I did use AI for the boilerplate code (I was unfamiliar
with the `unittest` library before), but adapted and completed the test cases from there.

This surfaces another issue though: loading a thread means -- most of the time --
duplicating a sizeable chunk of the context that is already present. I could manually weed
out duplicates and redundant tool call responses to keep the history clean, but that seems
like a relatively unreliable solution.

= Overall Project Considerations

#time_context[19.09.2026]

Some things cannot -- and should not -- be done by an AI agent, such as provisioning API
keys, paying for services or setting up physical infrastructure. Something worth
considering may be an agent specialising in "human interaction", that guides the user in
what they need to do to facilitate the element of the project that the AI consultancy
needs.

Regarding the paper, I think I should also include a section on how the system prompts
were designed (as soon as I have them), as that is also a vital part of any MAS. I will
keep the prompts relatively light-weight and take inspiration from `mini-SWE-agent`.
@Yang_SWEAgent

= Orchestration system

#time_context[09.10.2026]

Now that the E-Mail-like communication system is finally done, there is one thing missing
that makes this collection of tool-equipped agents an actual _Multi-Agent-System_: The
orchestration layer. Currently, agents can complete tasks and communicate with each
other, but each step needs to be triggered manually (i.e. by a human). The next goal is to
get the agents to trigger _each other_ instead of relying on a nudge from outside for
every action they should take.

For a useful system of agents, three elements need to be present:

+ *Task Model*: what there is to do, which state it is in, whom it was assigned etc.
+ *Event scheduler / queue*: determine which agent runs next
+ *Agent runner*: runs the actual API request and inspects the results; adding or
  subtracting to/from the event queue

These elements result in a relatively simple agent loop:

#figure(
  caption: "Pseudocode for the agent loop",
  kind: image,
  supplement: "Fig.",
)[
  ```pseudocode
  while there are events:
    event = queue.pop()
    result = event.assigned_agent.run(event.task)
    update task state based on result
    queue.add(result.produced_events)
  ```
]

== Task structure

Currently, the LLMs would need to hold all tasks, their requirements, dependencies etc. in
context and the structure relies on their remembering what happened. This is fairly
unreliable as LLMs are prone to hallucinating, their context may get unexpectedly
compressed or they may simply stray from their assigned task. As such, a `Task` model
would separate the concern of keeping the "mission-critical information" in a
deterministic and reproducible manner. This makes the current `Inbox`/`Thread` system the
_transport layer_ for the task records.

A `Task` will hold information about who it was assigned to (and by whom), its
status#footnote[Example: `pending`, `in_progress`, `awaiting_review`, `done`, `failed` or
  `blocked`], the `thread_id` of the conversation that this task resulted from, as well as
the result of the task.

When the user sends a message to the CEO, this creates a root task, from which all other
tasks are delegated. As soon as the root task completes or all other tasks below are
blocked, a turn has finished and the CEO can formulate a reply to the human.

#figure(
  caption: "Example Task Tree",
  kind: image,
  supplement: "Fig.",
)[
  ```
  User request
  └── CEO task (root)
      ├── Engineering lead task
      │   ├── Developer task (implement feature)
      │   └── QA task (review feature)
      └── Market research lead task
          └── Analyst task
  ```
]

#time_context[12.10.2026]

The task structure is now implemented and it seems to work very nicely. Unit tests have
also been written and pass, as well as a small testing workflow that actually calls the
inference API and has the agents in a company introduce themselves to each other. There is
still something weird going on with the function that creates/overwrites the agent
history, so that will need to be fixed before moving on to more elaborate workflows.

= Caching Viability Assessment

As the volume of text that is processed by the inference provider grows, it would make
sense to introduce prompt caching. There has been research on using prompt caching for
long-range agentic tasks @Lumer_PromptCaching, but I'm not sure of the benefits yet since
I will be frequently re-writing the LLM's conversation history as the agent loads and
unloads threads from context. On the other hand, this may also be something to measure and
graph in the paper.

There is one issue though: As I'm currently using Ollama's cloud infrastructure as the
inference backend, I have no access to the prompt caching statistics. They are confirmed
to be using an internal KV cache for shared prompt prefixes, but they don't offer any
endpoints to change that or to see the effectiveness of the caching. Other providers may
show the statistics so I could look into getting e.g. an OpenAI API key for that test.

Alternatively, I could also self-host a smaller dense model (`gemma4:12b` should fit with
a reasonable context window) or a MoE#footnote[*M*\ixture *o*\f *E*\xperts (architecture):
  allows a fraction of all parametres to activate for any given token, resulting in less
  VRAM usage] model (I've previously gotten a Qwen coder model to work quite reliably) via
`llama-server` or similar, where I would have full control over the model. This would also
allow me to set custom parametres that I can be sure are actually implemented. While
Pydantic AI does expose settings for more advanced parametres in their `Agent`
configuration, it is still at the inference provider's discretion to actually accept and
respect those parametres.

= History Surgery Revision<history-surgery>

#time_context[20.10.2026]

I've stumbled upon a bug that was quite hard to find and that seems to be the cause of
some unpredictable behaviour that has lead to e.g. agents executing the same tool call
endlessly because the patch that _would_ be introduced into their history by the tool
wasn't visible in that run, as Pydantic AI makes a copy of the agent's history at the time
of a `run_sync()` call and modifies that history until `run_sync` returns, which is not
necessarily after only one call to the LLM.

This means that functions that changed `Algnaut.current_context` did change the context,
but it didn't reflect in Pydantic's copy of the history. After a call to `run_sync`,
`current_context` then gets overwritten by `result.all_messages()` anyway to ensure that
the program and the agent actually see the same history. Consequently, tools like
`load_thread` shouldn't modify the LLM's context directly, but rather return their results
in plaintext. This also means that any KV cache built by the inference provider doesn't
get invalidated as the tool call result is a simple append operation, incurring no cache
costs.

The only situation in which _modifying_ -- instead of _appending_ -- the agent's history
is actually necessary is when the agent needs to unload a thread from its conversation
history. This is mainly done to keep threads that are no longer needed out of the context
window. Here, all messages with the `conversation_id` corresponding to the thread that
should be removed are erased from context, leaving only the tool call that loaded them in
the first place. Here, the tool call result gets *modified* to inform the agent that the
conversation was unloaded. This means that the conversation history keeps its tool
call/result structure. This is vital because malformed histories can have unpredictable
consequences, with some providers even going as far as to return an HTTP 400 error if the
history has tool calls that never got a result. While Pydantic AI does perform some
cleanup of the history before sending it to the inference API, only relying on those
reparation mechanisms would be unreliable.

It should be noted that I did use GLM-5.3 with the DeepSeek Harness to scan the files and
also look for possible causes of the bug in Pydantic's source code, which lead to the
identification of the history-copying behaviour of Pydantic AI, which I believe I would
hardly have found otherwise.

= Agent behaviour

#time_context[28.10.2026]

Since the majority of the MAS is now functional, I can test and experiment more with how
agents actually act in their environment, how they communicate with each other as well as
how they handle the delegation of tasks. Real-world testing now surfaces patterns and
phenomenons which I didn't account for in my initial implementation as I didn't anticipate
issues of this kind. For example, an agent may exhibit undesirable behaviour by way of
repeatedly calling the same tool with the same parametres, expecting different results.
The orchestration system doesn't currently implement any safeguards against this over-use
of compute resources, leading to an infinite loop lasting until the user runs out of
credits on the inference API. Of course, this is highly counterproductive.

Based on the findings outlined in @history-surgery as well as the agent's developed
overview of the project, I further used the AI model to code a generic wrapper for agent
tools which recognises such repeating patterns and breaks the cycle by informing the LLM
of the cycle it currently finds itself in, as well as suggesting other paths that may lead
to the agent getting "unstuck" from the cycle it is in. If the LLM continues the tool
calls regardless, a hard limit will be enforced, leading to the `run_sync` escalation
ladder continuing to the next model tier. The wrapper implements the `__wrapped__`
attribute so Pydantic AI still has access to docstrings, return types and other attributes
it uses to extract the information it supplies the LLM with when creating the tool call
definitons.

== Context and Clarity Requirements

#time_context[02.11.2026]

When giving the MAS concrete tasks to solve and checking the logs to see what walls the
agents seem to hit, I've come across some interesting places where the LLMs seem to need a
bit of a nudge to avoid overthinking a minor issue and thus spending many tokens on
inconsequential matters. As such, I have implemented a few small changes to the
information that is provided to the LLMs by various tools as well as the system prompt.
Some examples of what was changed include:

+ The LLM doesn't know its own ID, which seems to be an issue even though it never needs
  it. Nevertheless, `index_algonauts` now also informs the agent of its own ID.

+ The CEO doesn't know that the system operates synchronously, so it starts looking for a
  `wait` tool before it checks its mail again. When it doesn't find one, it spends a lot
  of time reasoning about what to do. Therefore, the system prompt now explains how the
  system works to each agent.

+ The CEO frequently tries to implement the project without delegating any tasks, but it
  doesn't have access to the necessary tools. To better inform the agent on how it should
  approach the project, I have clarified the procedural requirements in the CEO's system
  prompt.

+ The agents don't know what working directory they are in, leading to a tedious process
  of failed tool calls to find it out. This often leads to the `run_sync` function
  upgrading the models, resulting in higher costs. This has been mitigated by including
  information on the working directory in the system prompt for every agent.

+ LLMs have no information about the world beyond their knowledge cutoff, resulting in
  quite some funny behaviour when analysing their reasoning tokens. When confronted with
  up-to-date information from e.g. a web search, they begin to assume that their
  environment is a simulated future of some sorts, or other equally absurd scenarios. To
  mitigate this, all Algonauts have received a new tool (`environment_information`) that
  gives them basic information such as the current time and date as well as weekday, with
  more information to come if I notice that something is missing during testing.

== Graceful Error Handling

Once agents start to perform longer tasks and coordinate with each other, interesting
things start to appear that I did not anticipate. For example, the agent hits a usage
limit for requests per run. While I could simply set the limit ridiculously high, this
doesn't seem like an elegant solution. So far, I've been trying to implement a
`Capability` that warns the agent when it's nearing the limit, but the agents simply seem
to ignore it and hit the limit regardless. Since hitting the limit gives a Pydantic error,
gracefully handling it without ignoring it outright is hard.

#time_context[08.11.2026 -- morning]

I have mitigated this issue by implementing the aforementioned capability for the agent to
receive a warning when it's close to its request limit. However, while the agent does
receive the warning, I have yet to observe any steps being taken to answer before the
limit is reached. Reaching the limit leads to a tool call error that is not uniform
depending on which tool was called, so catching it nicely is almost impossible. I have
also implemented the possibility to disable the request limit altogether, though users
shouldn't have to rely on that for the system to work. For now, I will move on to more
pressing matters, as users are unlikely to choose tool calls limits that are so low that
the agent hits them.

#time_context[08.11.2026 -- evening]

I have looked at the problem with fresh eyes and realised that I was writing the warning
as a `SystemPromptPart`. Some providers ignore blocks marked as a system prompt if they're
not at the beginning of the conversation, resulting in the block being sent but ignored. I
have now modified it so it looks like an additional user request and the LLMs have started
reacting very efficiently to the warning.

Another issue was that since the warning now was a user message and no longer a system
prompt part, the AI was prompted to respond after each warning. This meant that even if
the LLM formulated its final response and finished its cycle, the warning that it is now
one request closer to its limit would again prompt the next response. This would repeat
until the requests are _actually_ exhausted, when Pydantic would throw an error. What is
more, the errors weren't always the same ones, and finding out why was a great "aha"
moment:

Firstly, The `prepare_tools` function of the `WrapUpNearRequestLimit` capability removes
all tool call definitions from context when the agent has only one request left, so the
agent _cannot_ call any more tools and has to respond directly. However, this only removes
*function* tools, not the native `WebSearchTool` that `OpenAIChatModel` uses (which is
what `LiteLLMModel` seems to be based on). However, since `OpenAIChatModel` doesn't
support native web search (it uses local DuckDuckGo instead), it raised a `UserError` when
applying the tools to the agent's run. This is mitigated by explicitly disabling the
native search tool parametre in the capability assignment.

Secondly, I had mistakenly made the request cap persist across agent turns, meaning that
the agent had a lifetime budget of requests instead of requests per turn. To fix this, the
orchestrator now creates a separate `RunUsage` object for each turn, adding it to the
agent's global usage pool upon run completion. This ensures that the capability reading
from `ctx` sees the per-run usage and not the usage for all the calls the agent has made.

Lastly, the remedy for the orchestrator sending request limit warnings back-to-back was to
change the way it sends the warning: Instead of making it a separate prompt, it is now
injected as a request part to the last prompt, meaning it doesn't separately trigger
another response. As such, the first time the agent triggers the end of the loop using a
plain response without tool calls, it is actually finished, the per-run usage is reset and
the agent is ready for the next turn.

= Full Agent Runs <full-runs>

#time_context[21.11.2026]

A lot has happened in the past few days, as I have implemented a full analytics suite
using AI coding tools to speed up the process (it's a lot of boilerplate code, csv schemas
etc.). I now have several full runs in which the whole MAS collaborates and churns for
about 45 minutes, producing a fully functional weather data aggregation API (this is my
test task) that caches responses from multiple third-party weather API providers.
Everything that happens is logged in CSV files that can be used to supply the data for the
numerical analysis of the results in the paper.

It may be due to the fact that I selected too generic of an example, but the results
significantly exceeded my expectations. From a single prompt to the CEO, the team
coordinated on researching potential API endpoints, assessing factors such as cost, rate
limits and reliability and reporting it back to the corresponding team lead. Afterwards,
the development team implemented and iterated on the server backend, with strict checking
for compliance with the documentation issued by the research team. All in all, this
process resulted in a well-documented, fully useable API that I could deploy directly. I
didn't need to do anything besides following the steps outlined in the repository
`README.md` file.

Below is the exact prompt I used, with no further user instructions:

#align(center, box(width: 80%)[_A client needs a "Unified Weather & Air Quality" API. They
don't want to manage multiple API keys for different providers. We need to build a proxy
service that aggregates data from at least two different weather APIs, normalizes the
output into a single custom JSON format, and caches results for 15 minutes to save
costs._])

== Extracting Analytics Data

A full run as described in @full-runs produces over 7 MB of analytics data in the form of
logs and `.csv` files (that equates to around 35k lines). With all this data, I can now
find interesting patterns. While there are some things that I wanted to measure and
compare from the start, I have noticed some interesting measurements that can be made to
better showcase the process the harness itself uses, making the evaluation more
project-specific.

As such, here are some things that I will measure and showcase in graphs containing data
extracted directly from the run-specific `.csv` files:

+ A multi-run overview showing the most important metrics for each run (total/failed tool
  calls, messages exchanged, wall time, token usage, goal reached)

+ task delegation tree, showing the hierarchical structure of task delegation and their
  order (shows how the org chart structure (recall @org-chart from a while ago) behaves in
  a real-world example)

+ task completion timeline, with percentage of total tasks completed over time (shows how
  quickly the agents create / catch up with tasks)

+ queue wait vs. execution time per task, per agent (shows the bottleneck that is
  synchronous execution)

+ context growth within a turn (this also shows the `unload_thread` tool in action)

+ heatmap of which agent uses which tools and how often (this also shows the role
  specialisation/distribution)

Unfortunately, the cloud provider I'm using (Ollama Cloud) doesn't expose the cache hit
statistics, though they would also have been quite interesting to see. For now, I'm going
to leave them out and maybe revisit if I can use e.g. an OpenAI or Anthropic API key, as I
believe they report cache hits.

For the graphs themselves, I will be using typst directly to extract the information from
the CSV files and display it in graphs. This way, I can make reausable functions where I
can change the source of information and the graphics update automatically, should the
need for data from different runs arise. Since writing advanced typst code in my paper is
definitely not the purpose of this project, I will be relying on the help of AI coding
tools to write the rudimentary code that extracts and displays the data. However, the
ideas for the graphs themselves as well as the data I use for it and the conclusions I
draw, those are mine. The AI serves strictly as an implementation tool so I don't waste
time learning a new scripting language to make graphs in my paper.

= Pydantic AI Library Patch

#time_context[01.12.2026]

As the time of the deadline nears, I work less and less on the project itself and much
more on the paper, gathering data and finishing touches to the project. However, something
that kept occuring was agents getting seemingly completely harmless commands denied when
executing the `run_command` tool of the `Shell` capability inside of the `Coder` aggregate
capability. For example, an agent running something like `cd /sandbox && echo "test"`
would see that both the `cd` and the `echo` commands were denied. I double- and
triple-checked to see that I never defined a command allowlist anywhere and the docs
confirmed my theory that the default behaviour of the `Coder` capability was to initialise
a `Shell` with `denied_commands=[]`, meaning that everything is allowed. However, this
seemed not to be the case. When I then checked the actual implementation of the
`Coder.__init__()` function, `Shell` was defined with a default set of `allowed_commands`,
meaning that an automatic whitelist was built, even though I never passed anything to
`Coder`. Seeing as this was a relatively simple patch to apply in comparison to
re-creating the entire `Coder` class as a composite of multiple other capabilities, I
simply modified the library source file and added a `make` target for applying the patch.
I also modify the venv that gets created inside the container to include the patch, and
tests have shown the agents now have access to the expected toolset---that is to say, an
unrestricted command line. Since they are designed to run in Docker containers, I deem
that acceptable.

= Paper Completion

#time_context[03.12.2026]

I'm now in the very final stages of writing the paper, and I have all the conclusions and
data I need. The last thing to do is to gather more data so the results are more
significant, for that I will need to find some more "toy projects" to implement.

I will also let an AI proofread the entire paper, highlighting any typos or grammar
mistakes. No passages are written by AI, I use it only to highlight errors as I don't have
a spell-checking setup for writing in Typst (the language in which this journal and the
paper are written). As per my _Projektvereinbarung_, this is the disclaimer of the extent
of AI use in this project, but another one is also included directly in the paper itself.

#pagebreak()
#bibliography("bibliography.bib", style: "ieee")

