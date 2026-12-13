const BROKER=false
const hex=bytes=>Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')
const encode=s=>new TextEncoder().encode(s)
async function connect(){
 const bridge=SNAPSHOT.bridge
 if(!bridge)return pop('进入本机编辑','<p>当前为只读摘要。请在工作台设置中启用本机连接，再重新打开 HTML。</p>')
 const endpoint='http://127.0.0.1:'+bridge.port
 const nonce=hex(crypto.getRandomValues(new Uint8Array(16)))
 toast('正在验证本机服务…')
 try{
  const result=await fetch(endpoint+'/verify/'+nonce,{signal:AbortSignal.timeout(9500),credentials:'omit',redirect:'error'})
  const {signature}=await result.json()
  const key=await crypto.subtle.importKey('jwk',{kty:'RSA',n:bridge.public.replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,''),e:'AQAB'},
    {name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['verify'])
  if(!await crypto.subtle.verify('RSASSA-PKCS1-v1_5',key,Uint8Array.from(atob(signature),c=>c.charCodeAt(0)),encode(nonce)))throw Error()
  location.assign(endpoint+'/')
 }catch{
  toast('本机服务不可用或身份未通过，保留只读摘要。请检查本机访问权限后重试。')
 }
}
async function authenticate(pair=false,quiet=false){
 const post=data=>fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}).then(r=>r.json())
 const client=localStorage.getItem('lab-client')
 const {nonce}=await post({})
 let result
 if(pair){
  const key=hex(crypto.getRandomValues(new Uint8Array(32)))
  const code=hex(await crypto.subtle.digest('SHA-256',encode(key))).slice(0,8)
  $('#content').textContent='请在本机授权窗口核对配对码 '+code
  result=await post({nonce,pair:key})
  if(result.token)localStorage.setItem('lab-client',key)
 }else if(client){
  const key=await crypto.subtle.importKey('raw',encode(client),{name:'HMAC',hash:'SHA-256'},false,['sign'])
  result=await post({nonce,proof:hex(await crypto.subtle.sign('HMAC',key,encode(nonce)))})
 }
 if(!result?.token){
  if(quiet)return false
  $('#content').innerHTML='<h2>本机连接尚未授权</h2><p>首次配对将允许此浏览器读写登记项目。请核对 Windows 窗口显示的配对码。</p><button id="pair">授权此浏览器</button> <button id="summary">返回只读摘要</button>'
  $('#pair').onclick=()=>startWorkbench(true).catch(fail)
  $('#summary').onclick=()=>history.back()
  return false
 }
 token=result.token
 return true
}
let reconnectTimer
async function reconnect(){
 if(reconnectTimer||offline||!BROKER)return
 reconnectTimer=setInterval(async()=>{
  try{
   if(!localStorage.getItem('lab-client'))return
   const old=token
   if(!await authenticate(false,true)){token=old;return}
   const next=await api('sync')
   for(const s of tabs){
    if(!s.experiment){
     await api('restore',{...sessionArgs(s)})
     await putDraft(s)
     continue
    }
    const fresh=await api('read',{project:s.project,eid:s.experiment,background:true})
    if(s.changed||s.dirty){
     await api('resumeDraft',{...sessionArgs(s),text:s.text,base:s.base,base_hash:s.base_hash,eid:s.experiment})
     await putDraft(s)
    }else Object.assign(s,fresh)
   }
   db=next;clearInterval(reconnectTimer);reconnectTimer=null
   if(!doc)render()
   else if(!doc.changed&&!doc.dirty)render()
   toast('本机连接已恢复，已核对正式记录。未确认的操作请检查后再提交。')
  }catch{}
 },5000)
}
async function startWorkbench(pair=false){
 if(BROKER&&!await authenticate(pair))return
 db=await api('sync')
 render()
 setInterval(()=>refresh().catch(fail),8000)
}
