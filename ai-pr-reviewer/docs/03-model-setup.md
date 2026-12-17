# 3. Set up the model

**Goal:** a chat model deployment that the reviewer can call, and three values written down: the **endpoint**, the
**deployment name** and an **API key**.

Menu names in Azure change from time to time. If a label below does not match, look for the closest one.

## Step 1: Create a deployment

1. Open Azure AI Foundry (`https://ai.azure.com`) and sign in with your Azure account. Open or create a project.
   Creating a project also creates the Azure resource that will host the model.
2. Open the model catalog (called *Models + endpoints* or *Model catalog*) and search for a chat model such as
   `gpt-4.1-mini`.
3. Choose **Deploy**. Keep the suggested deployment name or type your own, and write the name down exactly.
   *The deployment name is not the model name.*
4. Pick the deployment type your organization allows. Types that process data in any region are usually the
   cheapest. If your data must stay in a region or a geography, choose the matching type and expect a higher price.
5. Wait until the status says **Succeeded**.

**You should see:** your deployment in the project's list of deployments, with a chat playground you can type into.

## Step 2: Collect the three values

| Value | Where to find it | Looks like |
| --- | --- | --- |
| **Endpoint** | The deployment's details page in Foundry, or in the Azure portal: your resource > *Keys and Endpoint* | `https://my-resource.openai.azure.com/` |
| **Deployment name** | The name you chose in step 1 | `gpt-4.1-mini` |
| **API key** | The same *Keys and Endpoint* page (either key works) | a long random string |

**Use only the base of the endpoint.** If you copied a long address such as
`https://my-resource.openai.azure.com/openai/deployments/gpt-4.1-mini/chat/completions?api-version=...`, cut it back to
the part before `/openai/`. A wrong endpoint is the most common cause of a `404 Resource not found`.

Treat the key like a password. Never paste it into a chat, an issue or a file that is committed to git.

## Step 3: Check the connection

Set the three values as environment variables, then run a five-line check. This proves the model side works before
you add Azure DevOps to the picture.

**macOS or Linux**

```bash
export AZURE_OPENAI_ENDPOINT="https://my-resource.openai.azure.com/"
export AZURE_OPENAI_KEY="paste-your-key"
export AZURE_OPENAI_DEPLOYMENT="gpt-4.1-mini"
python -m pip install openai
python - <<'PY'
import os
from openai import AzureOpenAI
client = AzureOpenAI(azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"], api_key=os.environ["AZURE_OPENAI_KEY"],
                     api_version="2024-10-21")
reply = client.chat.completions.create(model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
                                       messages=[{"role": "user", "content": "Say hello"}])
print(reply.choices[0].message.content)
PY
```

**Windows PowerShell**

```powershell
$env:AZURE_OPENAI_ENDPOINT = "https://my-resource.openai.azure.com/"
$env:AZURE_OPENAI_KEY = "paste-your-key"
$env:AZURE_OPENAI_DEPLOYMENT = "gpt-4.1-mini"
python -m pip install openai
@'
import os
from openai import AzureOpenAI
client = AzureOpenAI(azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"], api_key=os.environ["AZURE_OPENAI_KEY"],
                     api_version="2024-10-21")
reply = client.chat.completions.create(model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
                                       messages=[{"role": "user", "content": "Say hello"}])
print(reply.choices[0].message.content)
'@ | python -
```

**You should see:** a short greeting. If you get an error:

| Error | Likely cause |
| --- | --- |
| `404 Resource not found` or `DeploymentNotFound` | The endpoint is not the base form, or the deployment name is wrong. Compare it letter by letter with the deployment list. |
| `401` | The key does not belong to the same resource as the endpoint, or it was copied with extra spaces. |
| `429` | The deployment's rate limit is too low or you are out of quota. Raise the limit or wait a minute. |
| `400 ... temperature` | You chose a reasoning model. See below. |

## Which model?

* **Start small.** An inexpensive chat model is good enough to see how the reviewer behaves. If reviews feel shallow
  or miss obvious problems, move to a stronger deployment by changing **only the deployment name**. Nothing else
  changes. [Page 7](07-measure-and-improve.md) shows how to compare two models with numbers.
* **Reasoning models** (for example the o-series or the GPT-5 family) refuse the `temperature` setting. Set
  `AZURE_OPENAI_TEMPERATURE` to `none`.
* **If your deployment rejects JSON mode** (an error about `response_format`), set `AZURE_OPENAI_JSON_MODE` to `0`.
  The reviewer then asks for JSON in the prompt only, and falls back to showing the model's text when it is not
  valid JSON.

## Signing in without a key (advanced)

If you leave `AZURE_OPENAI_KEY` empty, the reviewer uses Microsoft Entra ID (`DefaultAzureCredential`). That needs the
`azure-identity` package (a commented line in `ai-review/requirements.txt`) and an identity with the
*Cognitive Services OpenAI User* role on the resource. This works when you run it on your machine after
`az login`. The shipped pipeline file uses a key; running keyless inside Azure DevOps needs an Azure service
connection and changes to the pipeline file that this project does not provide yet.

## Cost and safety

* Set a **budget alert** on the Azure resource, so a mistake cannot surprise you.
* The key only lets the holder call your model. Keep it in a **secret pipeline variable**, never in the repository.
* Everything the reviewer sends goes to this resource, so its region and data-handling settings are what apply.
  See [How it works](01-how-it-works.md#what-is-sent-and-what-is-posted).

Next: [Try it on your machine](04-try-it-locally.md).
