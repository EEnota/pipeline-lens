import http from 'node:http'
import {getLlama,LlamaChatSession} from 'node-llama-cpp'
const llama=await getLlama({gpu:false})
const model=await llama.loadModel({modelPath:process.argv[2]})
const context=await model.createContext({contextSize:1024,threads:4})
const sequence=context.getSequence()
let chain=Promise.resolve()
http.createServer(async(req,res)=>{
 if(req.method!=='POST'||req.url!='/v1/chat/completions'||!['localhost:18183','127.0.0.1:18183'].includes(req.headers.host)||req.headers.origin){res.writeHead(403).end();return}
 let raw=''
 for await(const part of req){raw+=part;if(raw.length>8192){res.writeHead(413).end();return}}
 chain=chain.then(async()=>{
 const {messages}=JSON.parse(raw)
 await sequence.clearHistory()
 const session=new LlamaChatSession({contextSequence:sequence,systemPrompt:messages[0].content})
 try{
 const before=sequence.tokenMeter.getState()
 const content=await session.prompt(messages[1].content,{temperature:0,maxTokens:5})
 res.setHeader('content-type','application/json')
 const after=sequence.tokenMeter.getState()
 const total_tokens=after.usedInputTokens+after.usedOutputTokens-before.usedInputTokens-before.usedOutputTokens
 res.end(JSON.stringify({usage:{total_tokens},choices:[{message:{content}}]}))
 }finally{session.dispose()}
 }).catch(()=>res.writeHead(400).end())
}).listen(18183,'127.0.0.1',()=>console.log('Ready'))
