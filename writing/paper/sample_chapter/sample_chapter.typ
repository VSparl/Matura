// -------------------------------------------------------------------
// Imports & Setup
// -------------------------------------------------------------------
#import "../style.typ": expression, template

#show: template.with(
  label: "Sample Chapters",
  first_header_page: 4, // Don't show header/footer on abstract page
)

// Info box for comments in the sample chapters
#let info-box(title, content) = {
  block(
    stroke: red,
    inset: 1em,
    radius: 4pt,
    [
      #text(weight: "bold", title)

      #content
    ],
  )
}

#set text(hyphenate: false) // TODO determine what looks better

// -------------------------------------------------------------------
// Content
// -------------------------------------------------------------------

// ==========
//  Abstract
// ==========

#info-box("Incomplete information")[Since my project is not yet finished, I've included
  some placeholder information about the outcome of the project in the abstract. It will be
  revised once I'm aufficiently far along in the project.]

#{
  set align(center)
  set text(hyphenate: false)
  set heading(numbering: none)
  // restore default left-aligned footnote
  set footnote.entry(separator: align(left)[#line(length: 30% + 0pt, stroke: 0.05em)])
  show footnote.entry: set align(left)

  block(width: 80%)[
    = Abstract

    #v(1cm)

    Large Language Models (LLMs) are increasingly deployed not only as chat assistants but
    in the form of autonomous agents that plan, use tools and act on their environment.
    This paper investigates to what extent a multi-agent system can autonomously simulate
    a business team across multiple task sets -- a "synthetic firm" -- in order to design,
    develop and market a digital product. An orchestration platform, codenamed _Algonaut_,
    is designed and implemented on top of the Pydantic AI framework and a LiteLLM proxy
    server. The system is comprised of a hierarchical company with a CEO node, department
    managers as well as specialised worker agents and routes all inference through a
    single OpenAI-compatible endpoint to keep model providers interchangeable. The paper
    describes the system architecture, the implementation of the agent harness and its
    model-fallback mechanism and reports on experiments regarding tool-calling reliability
    and request diagnostics. The results indicate that while current models can already
    carry out structured, multi-step tasks, several bottlenecks -- such as context limits,
    coordination difficulties and tool misuse -- still constrain fully autonomous
    operation. The project is open source under the MIT license.#footnote[Codeberg
      repository: #link("https://codeberg.org/VSparl/Matura")]
  ]
}

#pagebreak()

// ==========================================================
= Introduction
// ==========================================================

== Motivation and Context

The use of Large Language Models (LLMs) has spread considerably in recent years, with
enterprises in the IT sector increasingly integrating AI (Artificial Intelligence) agents
into existing development workflows, but also developing new ways to utilise the potential
of these modern tools. @McKinsey_AI2026 @Gartner_Agentic The primary advantage provided by
such AI agents lies in the significant increase in speed when generating source code.
@Duan_Productivity While LLMs have largely exhausted the aspect of writing boilerplate
code#footnote[Sections of code that are repeated in multiple places with little or no
  alteration], their problem-solving skills are still rapidly advancing with new releases of
the language models, as recorded by benchmarks such as SWE-bench @SWE-bench, depicted in
@swe-bench-graph.

#figure(
  image("attachments/SWE-bench.png"),
  caption: [SWE-bench success by release date for recently released LLMs @SWE-bench_Leaderboard],
)<swe-bench-graph>

This direction of development facilitates a shift from simple, generative chat assistants
towards dynamic agentic workflows targeting a specific goal. As such, what used to be the
generation of a single output stream in response to a single prompt is increasingly
becoming a sequence of steps: iterative reasoninig about a task, tool calls, obervation of
the results and the repetition of this workflow until the goal has been reached.
Accordingly, the question is moving away from whether a single LLM can code a function and
rather towards establishing to what degree a collection of LLMs can plan, coordinate and
deliver a product the way a human team would.

== Problem Statement

Solo entrepreneurs frequently face severe bottlenecks in the early software prototyping
stage, as a single person must cover product management, system design, engineering,
quality assurance and marketing. This distribution of roles (or rather lack thereof) leads
to an extremely time-consuming development process that frequently results in projects
being abandoned or poorly maintained. At the same time, experiments in which AI agents are
tasked with managing a larger project autonomously and over longer periods of time have
shown promising capabilities, though the need for strict guidance and clear goals has also
become apparent. @Anthropic_Vend

This raises the question of whether multi-agent systems comprised of modern LLMs are able
to effectively simulate a business with different departments. If a group of agents, each
with a designated toolset and clear tasks, can cooperate on the development of a product,
then a solo developer could delegate the process to the autonomous "firm" and interact
with it the way one would with a hired consultancy.

== Research Questions<research-questions>

This project is guided by two research questions:

+ To what extent can an agentic multi-agent AI system autonomously replicate corporate
  departmental workflows to design, develop and market a digital product?
+ What architectural bottlenecks emerge during the simulation, and how do they impact
  product quality?

== Scope and Limitations

This project is limited by several factors. Firstly, it relies on third-party LLM APIs
and/or self-hosted open-weight models, so its behaviour is dependant on the capabilities
of the configured underlying models. Secondly, the context windows of the LLMs directly
affect how much of a proejct can be kept in memory. Thirdly, code and command execution
are intended to run inside rudimentary sandboxes, but a fully secure agent sandbox is
neither guaranteed, nor does it fall within the scope of this project. Lastly, the
interaction with and between the models is restricted to text-based communication, in
spite of the support for multimodality that some LLMs provide.

#info-box("Sample chapters")[At the time of writing of the sample chapters, the evaluation
  of the results is preliminary and qualitative, as it is based on the first working
  prototypes rather than the fully finished project.]

// ==========================================================
= Theoretical Foundations
// ==========================================================

== Large Language Models and Agentic Workflows

A Large Language Model (LLM) refers to the neural network trained to predict the next
token in a sequence, which allows for coherent text generation, answers to questions and
instruction following. While AI Agents are LLMs at their core, several additional
mechanisms expand the capabilities of the model:

+ *Function calling* lets the model execute a declared tool by responding with a special
  tool call syntax. The result of the tool call is returned to the model by injecting it
  into the conversation history.

+ *Structured outputs* constrain the model to produce output that conforms to a predefined
  schema, which is essential for reliable tool call arguments and message exchange between
  agents.

+ The *ReAct (Reason-Act) paradigm* @Yao_ReAct mixes reasoning steps with actions,
  allowing the model to reason, call tools and evaluate results in a loop rather than
  answering in a single step.

== Multi-Agent Systems

A Multi-Agent System (MAS) is a group of independently operating agents that collaborate
on achieving a shared goal. @Wooldridge_MASIntro In the context of this project, the most
relevant properties of a MAS are:

+ *Collaboration:* Agents exchange information and delegate subtasks to eachother.

+ *Communication topology:* The structure of how agents reach each other to exchange
  information, which follows a hierarchical structure in this project.

+ *Role specialisation:* Each agent has a distinct role -- defined by the system prompt
  and toolset -- so that the MAS as a whole covers a range of skills that no single agent
  could manage.

== Frameworks Overview

The backbone of this project is built upon two frameworks: Pydantic AI @PydanticAI is
used to define agents, supply them with tools and manage output validation as well as
conversation history. Its usage of Python's native type hinting system means that
structured otuput schemas and function signatures can be inferred directly from the code
itself, with the passed data being validated as soon as it reaches the class instantiation
phase. This keeps any error messages close to their source, allowing for safer code,
clearer error handling and saved resources.

The second essential element of the project is a standalone LiteLLM Proxy Server
@LiteLLM that acts as a router between the client application and the inference
provider(s). It exposes a single API endpoint (compatible with the OpenAI API schema),
making the location of the inference interchangeable. This means that nothing changes in
the client app if the LLMs run locally, e.g. via an Ollama instance, or on a cloud
provider plan. Moreover, the proxy server provides powerful opportunities for unified
logging or token usage, costs as well as errors. For development purposes, the tracking of
full model and tool call otuput can be enabled, though that is highly discouraged in
production environments, mainly due to privacy and storage concerns.

// ==========================================================
= System Design and Architecture
// ==========================================================

== Conceptual Model of the Simulated Firm

The "consultancy" is composed of three levels. The top level constitutes a single agent
that functions akin to the CEO of the company and is the only node with which the user
directly interacts. All other work is distributed internally by the CEO to 2^nd^-level
team leads, which are in turn responsible for assigning the actual tasks to their
respective employees, the worker agents. An example structure is shown in @org-chart.

#figure(
  image("attachments/org chart.svg", width: 70%),
  caption: [Organisational chart showcasing a potential structure of the MAS.],
)<org-chart>

The role of each agent is defined by a system prompt and a set of tool access rights. The
intended breakdown accross departments covers executive management (CEO), engineering,
quality assurance (QA) and market research. The exact agent roles and their tools are
described in detail in @teams.

== Technical Architecture and Pipeline Design

All inference requests are routed through the LiteLLM Proxy Server, which manages the
location of inference as well as fallback models and model settings. It acts as a router
between the API call made by the application and the API call made to the actual inference
provider. Because it sits at the point through which all requests pass, it can track token
usage, costs and API errors in a unified manner. USing a standalone proxy server also
keeps the python code clean, as requests to any model go to the same OpenAI-compatible
endpoint.

The proxy server can be deployed as a docker container on any ARM or x86-based device,
though for this project it was run on a Raspberry Pi 5 8GB. It necessitates a container
for the database (PostgreSQL) as well as a container for the proxy server itself. In
total, the observed resource usage was relatively stable around 5.5% CPU and 330MB RAM.

#info-box("Presentation")[Maybe I should put the information in the paragraph above in a
  table? Like resource/utilisation and then have storage/CPU/RAM? Or maybe this is another
  thing for the appendix, or I could leave it out completely.]

Users can provision API keys for the client application via the LitelLM web UI and link
the services they have access to, after which the application can query the available
models. Model configuration is file-based rather than done in the web UI to improve the
reproducibility of the setup. The default configuration file also enables the
`drop_params` flag, which causes parametres unsupported by a given inference provider to
be simply dropped rather than causing an HTTP error. This increases the reliability of the
model fallback mechanism employed by the client application, as different models within
the same escalation chain may be provided by different services.

State management is handled by the `Algonaut` class of the client application. Each agent
holds a short-term working memory in the form of its conversation history, with methods
for context compression, information injection and tool call results being managed
independently of the underlying LLM.

#info-box("Not yet finished")[I have yet to decide on specific techniques for memory
  management as well as the storage and injection of communication with other agents. I will
  update this section when I have more on this topic.]

== Communication and Task Handoff Protocols
#info-box("Not yet finished")[This section will be adjusted/completed once I have
  implemented the necessary functionality and gathered the necessary information from the
  project.]

Because all agents are implemented using Pydantic AI, they can use the framework's shared
context pool and call each other directly in code. Messages between agents differ along
three dimensions:

+ *execution type*: synchronous or asynchronous

+ *message receiver(s)*: a tool call, another agent, or multiple agents

+ *severity*: block until an answer is received, continue processing but demand an answer,
  or send the request without requiring a response

== Teams and Their Structure<teams>

#info-box("Formatting")[This section's formatting should probably be revised. I haven't
  yet found an alternative way of displaying the information, which is why it still looks
  like this. Maybe I should just put it into an appendix?

  Also, this section is not finished. There are more agents in other departments that I
  still need to fully define and set up.]

The coding team is structured as follows:

*Tech Lead*
/ Tasks:
- Communication with other teams
- Task delegation within the team
- Review of the final per-task result
/ Tools:
- `ask_member()`: synchronous question to a team member demanding an answer
- `send_to_member()`: asynchronous request / task delegation to a team member
- `broadcast_in_team()`: like `send_to_member()` but for the entire team
- `broadcast_in_company()`: like `send_to_member()` but for all other team leads
- `send_to_team()`: like `send_to_member()` but for another team lead
- Read-only file system access

*Developer*
/ Tasks:
- Implementation of the actual code changes
/ Tools:
- Read/write file system access
- Sandboxed shell execution
- Running tests (to avoid back-and-forth with QA for simple test runs)
- `ask_member()`, `send_to_member()`

*Code Reviewer / QA*
/ Tasks:
- Find bugs
- Uncover edge cases
- Code quality assessment
- Running tests
/ Tools:
- Read-only file system access
- Diff tools
- Testing tools
- `request_change()`: explain required changes one specific change at a time
- `ask_member()`, `send_to_member()`

The flow of a request could look like this:

+ External request to the team lead
+ Team lead breaks down / analyses the task
+ Assignment of the implementation to a developer
+ Developer writes code (in a sandbox)
+ Reviewer reports issues / bugs / edge cases
+ Developer fixes the issues
+ Reviewer runs tests and confirms quality
+ Team lead summarises the result and passes it back to whoever sent the initial
  request

// ==========================================================
= Product Development
// ==========================================================

#info-box("Purpose of this section")[This section will detail the steps of how the agents work together to
  develop the product, based on a real product that I will build with the agents. For this,
  I have to finish the code and actually build the product. This has of course not happened
  yet.]

== Phase 1: Strategic Ideation and Product Definition<generate-spec>

This section will describe how the agents handled market analysis, feature prioritisation
and the generation of a requirements specification that is then sent to the user (the
client).

== Phase 2: Iterative Software Development and Testing

This section will describe how the agents handled the actual delegation of tasks and
development as well as which agents were involved in what way.

== Phase 3: Go-to-Market and Asset Generation

This section will describe how the agents managed the landing page for the product,
pitches to e.g. investors and user documentation.

== Final Product

This section will describe the actual final product built by the agents. It will detail
the user experience as a custumer of the software product.

== Interaction With the Consultancy

This section will describe the experience of interacting with the project itself, so the
experience of the "client" interacting with the "consultancy" in terms of reliability,
autonomy, speed and other factors that are of interest to entrepreneurs.

// ==========================================================
= Evaluation and Discussion
// ==========================================================

#info-box("Purpose of this section")[In this section, I will evaluate how (and if) the
  project achieved its goal, along with bottlenecks, inaccuracies or missed opportunities.
  It is also the place where I will consider the impact of such a project on a larger scale
  in the ethical sense.]

== Evaluation Methodology<methodology>

This section will describe the criteria by which I judged the behaviour of the project.

== Findings and Analysis

This section will showcase the specific strengths and weaknesses I found based on the
criteria I defined in @methodology.

== Implications

This section will touch on the considerations of using AI agents for developing code. Some
points that I may write about:

+ The future of automated labout (also with respect to the job market)
+ Copyright and IP considerations
+ Democratisation of the creation of software
+ Climate and Energy impact of AI datacenters

// ==========================================================
= Conclusion
// ==========================================================

#info-box("Purpose of this section")[This section will serve as a summary of the most
  important stuff in this paper as well as some things I might do if I continue this
  project.]

== Summary of Core Findings

Here will be a short summary that addresses the research questions posed in
@research-questions.

== Future Outlook

Here will be some thoughts on ways to improve and extend the project. Some ideas that I
already know won't make it into the first version, but may be interesting to consider
nevertheless:

- implement support for A2A protocol agents so the system can communicate with existing
  agents
- system that lives directly in the production/staging server to facilitate direct access
  to infrastructure
- an agent specialised in "human interaction", which would delegate things like
  provisioning API keys or paying for external services (which cannot and should not be
  done by an autonomous agent) to a human

= Appendix

#info-box("Purpose of this section")[I think it may be useful to include the initial
  specification for the software product designed by the MAS (as detailed in @generate-spec)
  in the appendix, since the source code for that piece of software is not part of this
  project and the spec (and maybe the interactions with the human) would be the only thing
  coming close to a demo of the actual process and interaction with the MAS, not just the
  final product.]

#pagebreak()
#bibliography("bibliography.bib", style: "ieee")
