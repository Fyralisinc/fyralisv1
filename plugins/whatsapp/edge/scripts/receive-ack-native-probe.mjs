// Execute installed native socket registration/receive processing, stubbing transport and decryption only.
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { mock } from 'node:test';
import { readFile,writeFile,unlink } from 'node:fs/promises';
const base = new URL('../node_modules/@whiskeysockets/baileys/lib/', import.meta.url);
await import(new URL('index.js', base)); // Use the package's supported initialization order.
const utilsURL = new URL('Utils/index.js', base);
const utils = await import(utilsURL);
const { proto } = await import(new URL('../WAProto/index.js', base));
const scenario = process.argv[2] ?? 'text';
const sent = [], order = [], upserts = [], errors = [];
let resolveDone;
const done = new Promise(resolve => { resolveDone = resolve; });
const ws = new EventEmitter();ws.isOpen = true;
const ev = new EventEmitter();ev.buffer = () => {};ev.flush = () => resolveDone();
const raw = {tag:'message',attrs:{id:'fixture-id',from:'123@lid',recipient:'456@s.whatsapp.net',type:({audio:'audio',image:'image',pdf:'document'})[scenario]??'text'},content:[]};
if (scenario === 'offline') raw.attrs.offline='1';
if (scenario === 'msmsg') raw.content=[{tag:'enc',attrs:{type:'msmsg'}}];
const fullMessage = {key:{id:'fixture-id',remoteJid:'123@lid',fromMe:true},message:{conversation:'fixture'}};
if(scenario==='audio')fullMessage.message={audioMessage:{mimetype:'audio/ogg'}};
if(scenario==='image')fullMessage.message={imageMessage:{mimetype:'image/jpeg'}};
if(scenario==='pdf')fullMessage.message={documentMessage:{mimetype:'application/pdf'}};
if (scenario === 'ciphertext') {
  fullMessage.messageStubType=proto.WebMessageInfo.StubType.CIPHERTEXT;
  fullMessage.messageStubParameters=[utils.MISSING_KEYS_ERROR_TEXT];
}
const parent = {ev, ws, authState:{creds:{me:{id:'456@s.whatsapp.net',lid:'123@lid'}}},
 processingMutex:{mutex:fn=>fn()},signalRepository:{},
 sendNode:async node=>{sent.push(node);order.push('ack');if(scenario==='ack_failure')throw new Error('transport failure');},
 sendReceipt:async()=>{},
 upsertMessage:async(msg,type)=>{order.push('upsert');upserts.push(type);resolveDone();if(scenario==='storage_failure')throw new Error('local write failed');},
 onUnexpectedError:err=>{errors.push(err);resolveDone();},
};
mock.module(new URL('Socket/messages-send.js',base).href,{namedExports:{makeMessagesSocket:()=>parent}});
mock.module(utilsURL.href,{namedExports:{...utils,
 decryptMessageNode:()=>({fullMessage,category:'peer',author:'456@s.whatsapp.net',decrypt:async()=>{order.push('decrypt');}}),
 decodeMessageNode:()=>({fullMessage}),
 cleanMessage:()=>{},getHistoryMsg:()=>undefined,
}});
let moduleURL=new URL('Socket/messages-recv.js?native-ack-probe',base);
let mutation;
if(process.argv[3]==='remove-clean-ack') {
 const original=new URL('Socket/messages-recv.js',base);
 const source=await readFile(original,'utf8');
 const changed=source.replace(/                    \/\/ Fyralis: restore clean-decrypt transport ACK[\s\S]*?                    await upsertMessage/, '                    await upsertMessage');
 assert.notEqual(changed,source);
 mutation=new URL('Socket/fyralis-ack-mutation-'+process.pid+'.js',base);
 await writeFile(mutation,changed);moduleURL=mutation;
}
let makeMessagesRecvSocket;
try {({makeMessagesRecvSocket}=await import(moduleURL));}finally {if(mutation)await unlink(mutation);}
makeMessagesRecvSocket({logger:{trace(){},debug(){},info(){},warn(){},error(){resolveDone();}},maxMsgRetryCount:0,shouldIgnoreJid:()=>false});
ws.emit('CB:message',raw);
let timer;
try {await Promise.race([done,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('native receive did not complete')),2000);})]);}finally{clearTimeout(timer);}
// Native processing can continue through buffered flush after upsert resolves.
await new Promise(resolve=>setImmediate(resolve));
assert.equal(sent.length,1);
assert.equal(sent[0].tag,'ack');assert.equal(sent[0].attrs.class,'message');
assert.equal(sent[0].attrs.id,raw.attrs.id);assert.equal(sent[0].attrs.to,raw.attrs.from);
assert.equal(sent[0].attrs.recipient,raw.attrs.recipient);
if(scenario==='ciphertext') {assert.equal(sent[0].attrs.error,String(utils.NACK_REASONS.ParsingError));assert.equal(upserts.length,0);}
else {
 assert.equal(sent[0].attrs.error,undefined);
 if(scenario==='ack_failure'||scenario==='msmsg')assert.equal(upserts.length,0);
 else {assert.equal(upserts.length,1);assert.ok(order.indexOf('ack')<order.indexOf('upsert'));}
}
if(scenario==='offline')assert.deepEqual(upserts,['append']);

process.stdout.write(JSON.stringify({scenario,clean_ack:scenario!=='ciphertext',ack_before_upsert:order.indexOf('ack')<order.indexOf('upsert'),upserts:upserts.length})+'\n');
