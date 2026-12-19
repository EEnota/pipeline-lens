import {getLlama,LlamaChatSession} from 'node-llama-cpp'
import {writeFileSync} from 'node:fs'
const cases=[
 ['row_count: 1 -> 0','missing'],
 ['row_count: 1 -> 3','duplicate'],
 ['column_present: yes -> no','schema'],
 ['cell_is_empty: false -> true','empty'],
 ['row_count: 1 -> 1, same fields and values','clean'],
 ['row_count: 4 -> 0','missing'],
 ['row_count: 1 -> 2','duplicate'],
 ['column_present: true -> false','schema'],
 ['cell_is_empty: no -> yes','empty'],
 ['row_count: 5 -> 5, identical rows','clean']
]
const base='Classify the change in two snapshots. Reply with exactly one label: missing, duplicate, schema, empty, clean.'
const prompts={A:base,B:base+' Rules: if a row count falls to zero return missing. If one row becomes many return duplicate. A vanished column means schema. An existing cell becoming blank means empty. Identical data means clean. Do not infer the cause.'}
const llama=await getLlama({gpu:false})
const model=await llama.loadModel({modelPath:process.argv[2]})
const context=await model.createContext({contextSize:1024,threads:4})
const sequence=context.getSequence()
let results=[]
for(const seed of [17,41,83]) for(const [input,expected] of cases) for(const [variant,prompt] of Object.entries(prompts)){
 await sequence.clearHistory()
 const session=new LlamaChatSession({contextSequence:sequence,systemPrompt:prompt})
 const start=performance.now()
 const output=await session.prompt(input,{temperature:0.35,seed,maxTokens:12})
 session.dispose()
 results.push({seed,input,expected,variant,output,ms:Math.round(performance.now()-start),correct:output.trim()===expected})
 writeFileSync(process.argv[3],JSON.stringify({prompts,results},null,2))
}
console.log(['A','B'].map(v=>results.filter(r=>r.variant===v&&r.correct).length))
await llama.dispose()
