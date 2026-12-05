'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="app-token"]').content;
const labels = {whisper:'Whisper',breeze:'聯發科 Breeze',qwen:'阿里 Qwen'};
let jobs = [], selected = null, detail = null, tab = 'corrected', mode = 'triple', file = null, editing = false, polling = false;
const busyStates = new Set(['queued','running']);
const mmss = n => Math.floor(Number(n || 0)/60).toString().padStart(2,'0') + ':' + Math.floor(Number(n || 0)%60).toString().padStart(2,'0');
function notice(text){$('notice').textContent=text || ''; $('notice').classList.toggle('hidden',!text);}
async function api(path, body){
  const response = await fetch(path,{headers:{'X-App-Token':token,...(body ? {'Content-Type':'application/json'} : {})},method:body?'POST':'GET',body:body?JSON.stringify(body):undefined});
  const data=await response.json(); if(!response.ok)throw Error(data.error || '請求未完成'); return data;
}
function link(path, extra={}){return path+'?'+new URLSearchParams({id:selected,token,...extra}).toString();}
function prefs(){return {models:mode==='triple'?['whisper','breeze','qwen']:['whisper'],language:$('language').value,device:$('device').value,correction:$('correction').value,claude_model:$('claude-model').value,terms:$('terms').value,consent:$('consent').checked};}
function remember(){try{const value=prefs();delete value.consent;localStorage.setItem('meeting-settings',JSON.stringify(value));}catch(_){} }
function cloud(){ $('cloud-settings').classList.toggle('hidden',$('correction').value!=='claude'); remember(); }
function setMode(value){mode=value;document.querySelectorAll('[data-mode]').forEach(button=>button.classList.toggle('on',button.dataset.mode===mode));remember();}
function choose(value){file=value || null;$('file-name').textContent=file?file.name:'選擇或拖入錄音檔';}
function drawHistory(){
  const list=$('recent-list');list.replaceChildren();
  if(!jobs.length){const p=document.createElement('p');p.className='empty';p.textContent='還沒有錄音。';list.append(p);return;}
  for(const job of jobs){const button=document.createElement('button');button.className='recent-row'+(job.id===selected?' on':'');const title=document.createElement('strong'),sub=document.createElement('small');title.textContent=job.title;sub.textContent=new Date(job.created).toLocaleString()+' · '+job.stage;button.append(title,sub);button.onclick=()=>openSession(job.id);list.append(button);}
}
function progressRow(name, status, done, total, subtitle){
  const row=document.createElement('div');row.className='progress-row';const head=document.createElement('div');head.className='progress-label';const title=document.createElement('strong'),state=document.createElement('span');title.textContent=name;state.textContent=status;head.append(title,state);const bar=document.createElement('progress');bar.max=total || 1;if(done!=null)bar.value=done;const note=document.createElement('small');note.textContent=subtitle || '';row.append(head,bar,note);return row;
}
function currentText(){if(!detail)return '';return detail.texts[tab] || '';}
function drawText(){
  if(editing)return;
  const text=currentText(), container=$('transcript');container.replaceChildren();
  if(!text){const p=document.createElement('p');p.className='empty';p.textContent=tab==='corrected'?'校正稿尚未完成。可先看原稿或下載 Claude 整理包。':'這份稿件還沒有內容。';container.append(p);}
  for(const line of text.split('\n')){if(!line.trim())continue;const match=line.match(/^\[(\d+):(\d+)\]\s*(.*)$/);const row=document.createElement('div');if(match){row.className='line';const time=document.createElement('button'),body=document.createElement('span');time.className='time';time.textContent=match[1]+':'+match[2];time.onclick=()=>{const player=$('player');player.currentTime=Number(match[1])*60+Number(match[2]);player.play().catch(()=>{});};body.textContent=match[3];row.append(time,body);}else{row.className='plain-line';row.textContent=line;}container.append(row);}
  $('view-label').textContent=({manual:'人工校訂稿',corrected:'Claude 校正稿',changes:'修改紀錄',uncertainties:'待回聽疑點',...labels})[tab] || tab;
  $('download').href=link('/api/download',{name:tab+'.md'});$('download').classList.toggle('hidden',!text);
  $('edit').disabled=!text || busyStates.has(detail.job.state) || ['changes','uncertainties'].includes(tab);
  $('copy').disabled=!text;
}
function drawSession(){
  const job=detail.job;$('session-title').textContent=job.title;$('session-state').textContent=job.stage;
  const progress=$('progress-list');progress.replaceChildren();
  for(const key of job.models || []){const p=(job.progress || {})[key] || {};const state=({loading:'準備／下載中',running:'轉錄中',done:'完成',error:'未完成'})[p.state] || '等待中';progress.append(progressRow(labels[key],state,p.state==='loading'?null:(p.done || 0),p.total || job.duration || 1,p.total?mmss(p.done)+' / '+mmss(p.total)+' 錄音':p.error || '尚未開始'));}
  if(job.fusion){const f=job.fusion;progress.append(progressRow('Claude 融合校正',f.done+'/'+f.total+' 段',f.done,f.total,'已完成段落；不預估尚未量測的剩餘時間'));}
  $('job-error').textContent=job.error || '';$('job-error').classList.toggle('hidden',!job.error);
  const busy=busyStates.has(job.state);$('pause').classList.toggle('hidden',!busy);$('retry').classList.toggle('hidden',busy || job.state==='done');$('run-claude').disabled=busy || !detail.package;$('package-download').classList.toggle('hidden',!detail.package);$('package-download').href=link('/api/download',{name:'claude-package.md'});$('bundle-download').href=link('/api/bundle');$('import-corrected').disabled=busy;
  $('player').classList.toggle('hidden',!detail.audio);if(detail.audio){const url=link('/api/audio');if($('player').getAttribute('src')!==url)$('player').src=url;}
  const tabs=[['corrected','校正稿'],['manual','人工校訂'],...(job.models || []).map(key=>[key,labels[key]]),['changes','修改紀錄'],['uncertainties','疑點']];
  $('tabs').replaceChildren();for(const [key,label] of tabs){if(key==='manual'&&!detail.texts.manual)continue;const button=document.createElement('button');button.textContent=label;button.className=key===tab?'on':'';button.onclick=()=>{if(editing){notice('請先儲存或取消改字。');return;}tab=key;drawSession();};$('tabs').append(button);}drawText();
}
async function refresh(){if(polling)return;polling=true;try{jobs=(await api('/api/jobs')).jobs;drawHistory();if(selected){detail=await api('/api/session?id='+selected);drawSession();}}catch(error){notice(error.message);}finally{polling=false;}}
async function openSession(id){if(editing){notice('請先儲存或取消改字。');return;}selected=id;detail=await api('/api/session?id='+id);tab=detail.texts.manual?'manual':detail.texts.corrected?'corrected':(detail.job.models || ['whisper'])[0];document.body.classList.add('on-session');document.body.classList.remove('show-history');$('session').classList.remove('hidden');drawHistory();drawSession();}
function upload(value){return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();xhr.open('POST','/api/upload?name='+encodeURIComponent(value.name));xhr.setRequestHeader('X-App-Token',token);xhr.upload.onprogress=event=>{if(event.lengthComputable){$('upload-progress').value=event.loaded/event.total*100;}};xhr.onerror=()=>reject(Error('匯入失敗，請保留原檔並重試'));xhr.onload=()=>{try{const data=JSON.parse(xhr.responseText);if(xhr.status>=400)throw Error(data.error);resolve(data);}catch(error){reject(error);}};xhr.send(value);});}
async function action(path,body){try{await api(path,{id:selected,...body});notice('');await refresh();}catch(error){notice(error.message);}}
document.querySelectorAll('[data-mode]').forEach(button=>button.onclick=()=>setMode(button.dataset.mode));
for(const id of ['language','device','claude-model','terms'])$(id).addEventListener('change',remember);
$('correction').onchange=cloud;$('audio-file').onchange=event=>choose(event.target.files[0]);
for(const event of ['dragenter','dragover'])$('drop').addEventListener(event,e=>{e.preventDefault();$('drop').classList.add('over');});
for(const event of ['dragleave','drop'])$('drop').addEventListener(event,e=>{e.preventDefault();$('drop').classList.remove('over');if(event==='drop')choose(e.dataTransfer.files[0]);});
$('start').onclick=async()=>{if(!file)return notice('請先選擇一份錄音。');const settings=prefs();if(settings.correction==='claude'&&!settings.consent)return notice('請先確認同意把文字送給 Claude。');$('start').disabled=true;$('start').textContent='正在匯入';$('upload-progress').classList.remove('hidden');try{const job=await upload(file);await api('/api/start',{id:job.id,...settings});await refresh();await openSession(job.id);choose(null);notice('');}catch(error){notice(error.message);}finally{$('start').disabled=false;$('start').textContent='開始轉錄';$('upload-progress').classList.add('hidden');}};
$('refresh').onclick=refresh;$('history-toggle').onclick=()=>{if(selected){$('back').click();document.body.classList.add('show-history');}else document.body.classList.toggle('show-history');};
$('back').onclick=()=>{if(editing)return notice('請先儲存或取消改字。');selected=null;detail=null;$('player').pause();document.body.classList.remove('on-session','show-history');$('session').classList.add('hidden');drawHistory();};
$('pause').onclick=()=>action('/api/pause');
$('retry').onclick=()=>{const body={...detail.job,consent:detail.job.correction==='claude'};if(body.correction==='claude'){openClaudeDialog();}else action('/api/start',body);};
$('folder').onclick=()=>action('/api/open-folder');
function openClaudeDialog(){$('dialog-model').value=detail.job.claude_model || 'sonnet';$('claude-dialog').showModal();}
$('run-claude').onclick=openClaudeDialog;
$('claude-dialog').addEventListener('close',()=>{if($('claude-dialog').returnValue==='confirm')action('/api/start',{...detail.job,correction:'claude',claude_model:$('dialog-model').value,consent:true});});
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(currentText());notice('已複製目前這份稿。');}catch(_){notice('無法使用剪貼簿，可改下載文字檔。');}};
function setEditing(value){editing=value;$('editor').classList.toggle('hidden',!value);$('transcript').classList.toggle('hidden',value);$('save').classList.toggle('hidden',!value);$('cancel-edit').classList.toggle('hidden',!value);$('edit').classList.toggle('hidden',value);}
$('edit').onclick=()=>{$('editor').value=currentText();setEditing(true);};$('cancel-edit').onclick=()=>{setEditing(false);drawText();};
$('save').onclick=async()=>{try{await api('/api/save',{id:selected,text:$('editor').value});setEditing(false);tab='manual';await refresh();notice('已另存人工校訂稿；原始辨識稿仍保留。');}catch(error){notice(error.message);}};
$('import-corrected').onclick=()=>$('corrected-file').click();$('corrected-file').onchange=async event=>{const selectedFile=event.target.files[0];if(!selectedFile)return;try{const text=await selectedFile.text();await api('/api/import',{id:selected,text});tab='manual';await refresh();notice('已匯入校正稿。');}catch(error){notice(error.message);}event.target.value='';};
(async()=>{try{const saved=JSON.parse(localStorage.getItem('meeting-settings') || 'null');if(saved){for(const [id,key] of [['language','language'],['device','device'],['correction','correction'],['claude-model','claude_model'],['terms','terms']])if(saved[key]!=null)$(id).value=saved[key];mode=saved.models?.length===1?'single':'triple';}setMode(mode);cloud();const info=await api('/api/info');$('environment').textContent=(info.ffmpeg?'':'尚未找到 ffmpeg，請先依安裝說明完成設定。 ')+(info.claude?'已找到 Claude Code。':'如要自動校正，請另安裝並登入 Claude Code。');await refresh();}catch(error){notice(error.message);}})();
setInterval(()=>{if(!editing)refresh();},3500);
window.addEventListener('beforeunload',event=>{if(editing){event.preventDefault();event.returnValue='';}});
