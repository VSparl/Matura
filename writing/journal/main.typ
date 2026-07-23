// -------------------------------------------------------------------
// Document Metadata
// -------------------------------------------------------------------
#set document(
  title: [Process Journal -- Victor Sparleanu],
  author: "Victor Spârleanu",
  date: datetime.today(),
)

// -------------------------------------------------------------------
// Text Settings
// -------------------------------------------------------------------
#set text(
  lang: "EN",
  region: "GB",
  font: "Times New Roman",
  size: 12pt,
)
// Make all figures use sans serif font
#show figure: set text(font: "Arial", size: 9pt)
// Set figure supplements to be abbreviations (IEEE standard)
#show figure.where(kind: image): set figure(supplement: [Fig.])
#show figure.where(kind: table): set figure(supplement: [Tab.])

// Justify align
#set text(hyphenate: true)
#set par(justify: true)

// Make links visible
// #show link: underline
#show link: set text(fill: rgb("1a56db"))

// -------------------------------------------------------------------
// List Settings
// -------------------------------------------------------------------
// Abide by IEEE standards
#set enum(numbering: "1)a)i)")
#set enum(indent: 10pt, body-indent: 9pt)
#set list(indent: 10pt, body-indent: 9pt)

// -------------------------------------------------------------------
// Page Settings
// -------------------------------------------------------------------
#let first_page = 3  // The first page to show headers and footers
#set page(
  paper: "a4",
  margin: 2.5cm, // For PDF
  // margin: (left: 3cm, right: 2.5cm, top: 2.5cm, bottom: 2.5cm),  // For print & staple
  header: context {
    if counter(page).get().first() >= first_page {
      text(
        size: 9pt,
        fill: color.rgb(120, 120, 120),
        grid(
          align(left, context document.author.first()),
          align(center)[Kantonsschule Zug],
          align(right, context document.date.display("[day].[month].[year]")),

          columns: (1fr, 1fr, 1fr),
        ),
      )
    }
  },
  footer: context {
    if counter(page).get().first() >= first_page {
      align(
        center,
        text(
          size: 9pt,
          context counter(page).display("1"),
          fill: color.rgb(120, 120, 120),
        ),
      )
    }
  },
)

// -------------------------------------------------------------------
// Title Page
// -------------------------------------------------------------------
// Position title in top third of the page
#v(5cm)

// --- Title Section ---
#align(center)[
  #text(size: 16pt, fill: rgb("555555"))[Process Journal]

  #v(1em)

  // Main Title
  #text(size: 24pt, weight: "bold", [When Bots Build the Product -- Process and Performance of Agentic AI Teams])

  #v(1.5em)

  // Subject & Date
  #text(size: 14pt)[
    Kantonsschule Zug, Informatics

    #context document.date.display("[day].[month].[year]")
  ]
]

// Push the metadata section further down
#v(8cm)

// --- Metadata Section ---
#grid(
  columns: (1fr, 1fr),
  align: (right, left),
  column-gutter: 2em,
  row-gutter: 1.2em,

  // TODO Should I write "Author" or "Student"?
  [*Author*], context document.author.first(),
  // TODO Do I need to add anything to Mr. Jenni's Name?
  [*Supervisor*], [Thomas Jenni],
  [*Language Expert*], [Dr. Phil. Urban Zihlmann, MPhil],
)

#pagebreak()

// -------------------------------------------------------------------
// Table of Contents
// -------------------------------------------------------------------
#outline()
#pagebreak()

// -------------------------------------------------------------------
// Content
// -------------------------------------------------------------------

= 14.05.26 - 17.05.26: Spec and Tech Stack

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

== Next steps -- Setup & Tool Familiarity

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

== Python Implementation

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

= 27.06.26: System Design and User Workflow

I should anticipate the needs of the user when interacting with the AI system and build
the orchestration system around intuitive interactions from the ground up. This ensures
that the user has the right level of involvement in the development process of the
product, shortening the time and effort spent between idea and finished product. Axel
Ritterhaus's course on
#link("https://www.udemy.com/course/design-thinking-with-ai/")[Udemy] has helped me refine
the ideas and steps, even if I don't use AI for it, as it still provides a good reference
for the process of getting to a viable product.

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

= Summer Holidays -- Week 1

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

= Summer Holidays -- Week 2

== Inter-Agent Communication Protocol Selection

A vital component of any multi-agent-system (MAS) is the communication layer between the
AI agents. For this, there are several established protocols that enable efficient and
secure communication. After seeing what other people have said on the structure @Duan_A2A
and security @Louck_Security compared across different communication protocols, I have
decided to use Google's A2A protocol @Google_A2A for this project, as it is well-defined,
provides support for structured management of agents (e.g. using Agent Cards @AgentCard)
and it seems suited to the suite of libraries I'm currently using from a compatibility
perspective. It also plays well with heterogeneous pools of AI agents (agents are hosted
in different places with different tool sets, capabilities etc.), as will most likely be
the case in this project.

#pagebreak()
= Bibliography

#bibliography("bibliography.bib", style: "ieee", title: none)
