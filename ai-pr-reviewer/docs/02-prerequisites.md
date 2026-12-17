# 2. Prerequisites

Check these before you start. Missing one of them is the most common reason a setup stalls.

## Azure DevOps

* [ ] An Azure DevOps organization and a project, with a Git repository that gets pull requests.
* [ ] Permission to **create a pipeline** in that project.
* [ ] Permission to **edit branch policies** and **repository security** on the reviewed repository. In most teams
  that means a project administrator. If that is not you, ask one to do steps 5 and 7 of
  [Set up the pipeline](05-set-up-the-pipeline.md).
* [ ] **Parallel jobs.** New Azure DevOps organizations do not get free Microsoft-hosted agents by default. If your
  first run says *No hosted parallelism has been purchased or granted*, request the free grant (Microsoft has a form
  for this, and approval can take a few days) or use a self-hosted agent.

## A model

* [ ] An Azure subscription with an **Azure AI Foundry** or **Azure OpenAI** resource, and quota to deploy a chat model.
  If your company manages this, ask the platform team for: the endpoint, a key (or sign-in access) and a deployment
  name. [Page 3](03-model-setup.md) tells you exactly what to ask for.

## On your machine (only for the local trial and for contributors)

* [ ] Python **3.9 or newer** (`python --version`). The project is developed and tested on 3.12.
* [ ] `git`, or the ability to unzip a download.
* [ ] A text editor.

## Work items (recommended, not required)

The reviewer judges a change against the **acceptance criteria** of the linked user story. Without a linked work
item it still reviews against your standards, and says that no story was found. For the best results, link a work
item to each pull request and write acceptance criteria that can be checked in code.

## What it costs

You pay your model provider for the tokens used. At list prices for a small, inexpensive chat model, a review of a
small pull request with a few thousand tokens of rules costs a fraction of a cent. As a measured example, a
one-file change used about 5,400 input tokens and 900 output tokens. Larger pull requests cost more because the diff
is sent in full, up to a size limit (`MAX_DIFF_CHARS`).

Prices change, so look at your provider's current price list, and set a budget alert on the Azure resource.

## You will need to keep three values

| Value | Where it comes from |
| --- | --- |
| Endpoint | [Page 3](03-model-setup.md) |
| Deployment name | [Page 3](03-model-setup.md) |
| API key | [Page 3](03-model-setup.md) |

Next: [Set up the model](03-model-setup.md).
