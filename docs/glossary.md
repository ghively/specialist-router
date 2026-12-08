# Glossary

[Index](INDEX.md)

| Word | Meaning here |
|---|---|
| chain | steps in a row, each done by code or a model, each handing a result to the next |
| harness / engine | the program that runs the steps and calls the models |
| pipeline file | the list of stages the catalog chain's engine runs |
| lane | a named model server address; several addresses can share a lane |
| record | one item travelling through the catalog chain, gaining fields at each stage |
| gate | the point where code decides to release or hold |
| escalate | hold back (catalog chain) or ask a larger model (change-log chain) |
| supported | the source says it |
| useful | worth printing as an answer to that question |
| conformal set | the answers a model cannot rule out; one answer means it is sure |
| stand-in | a large model answering through a queue instead of a billed API call |
