// Copyright (c) 2026 STUDIO M360
// SPDX-License-Identifier: MIT
'use strict'

const el=id=>document.getElementById(id)
const text=(id,value)=>{el(id).textContent=value}
const missing='Nicht verfügbar'
const numberFormat=new Intl.NumberFormat('de-DE',{maximumFractionDigits:1})
const deltaFormat=new Intl.NumberFormat('de-DE',{maximumFractionDigits:1,signDisplay:'exceptZero'})
const timeFormat=new Intl.DateTimeFormat('de-DE',{dateStyle:'medium',timeStyle:'medium',timeZone:'UTC'})
const snapshots={live:[],demo:[]}
const sampleSnapshots=[
  {
    source:'demo',measured_at:'2026-01-15T10:00:00Z',cpu_percent:32,logical_cpu:12,
    ram_total_mib:32768,ram_available_mib:13568,disk_free_mib:145408,disk_total_mib:476160,
    nvidia:[{name:'Fiktives NVIDIA-Demogerät',driver:'Fiktiver Treiber',utilization_percent:26,
      memory_used_mib:2100,memory_total_mib:8192,temperature_c:57}],
    cuda_driver_api_version:'12.4',nvcc_on_local_path:false,
    findings:['Fiktive Ausgangsstichprobe. Keine Werte wurden auf deinem Rechner erfasst.'],
  },
  {
    source:'demo',measured_at:'2026-01-15T10:03:00Z',cpu_percent:19.5,logical_cpu:12,
    ram_total_mib:32768,ram_available_mib:15104,disk_free_mib:145395,disk_total_mib:476160,
    nvidia:[{name:'Fiktives NVIDIA-Demogerät',driver:'Fiktiver Treiber',utilization_percent:31,
      memory_used_mib:2380,memory_total_mib:8192,temperature_c:59}],
    cuda_driver_api_version:'12.4',nvcc_on_local_path:false,
    findings:['Fiktive zweite Stichprobe für den Vergleich. Die Werte zeigen nur ein mögliches Messbild.'],
  },
]
let checking=false
let measuring=false
let activeSource=null
let demoIndex=0

function cleanText(value,max=160) {
  return typeof value==='string' && value.trim() ? value.trim().slice(0,max) : null
}

function cleanNumber(value,minimum=0,maximum=Number.MAX_SAFE_INTEGER) {
  return typeof value==='number' && Number.isFinite(value) && value>=minimum && value<=maximum ? value : null
}

function dateOf(value) {
  const clean=cleanText(value,46)
  if (clean===null || !/(?:Z|\+00:00)$/.test(clean)) return null
  return Number.isFinite(Date.parse(clean)) ? clean : null
}

function timeLabel(value) {
  return value===null ? missing : timeFormat.format(new Date(value))+' UTC'
}

function unit(value,suffix) {
  return value===null ? missing : numberFormat.format(value)+(suffix ? ' '+suffix : '')
}

function capacity(value) {
  if (value===null) return missing
  return value>=1024 ? unit(value/1024,'GiB') : unit(value,'MiB')
}

function cleanSnapshot(raw,source) {
  if (!raw || typeof raw!=='object' || raw.source!==source) throw new Error('Messquelle nicht bestätigt.')
  const nvidia=Array.isArray(raw.nvidia) ? raw.nvidia.slice(0,8).filter(gpu=>gpu && typeof gpu==='object')
    .map(gpu=>({
      name:cleanText(gpu.name),
      driver:cleanText(gpu.driver,80),
      utilization:cleanNumber(gpu.utilization_percent,0,100),
      memoryUsed:cleanNumber(gpu.memory_used_mib),
      memoryTotal:cleanNumber(gpu.memory_total_mib),
      temperature:cleanNumber(gpu.temperature_c,-100,250),
    })) : null
  return {
    source,
    time:dateOf(raw.measured_at),
    cpu:cleanNumber(raw.cpu_percent,0,100),
    cores:Number.isInteger(raw.logical_cpu) ? cleanNumber(raw.logical_cpu,1) : null,
    ramTotal:cleanNumber(raw.ram_total_mib),
    ramAvailable:cleanNumber(raw.ram_available_mib),
    diskFree:cleanNumber(raw.disk_free_mib),
    diskTotal:cleanNumber(raw.disk_total_mib),
    nvidia,
    cuda:cleanText(raw.cuda_driver_api_version,40),
    nvcc:typeof raw.nvcc_on_local_path==='boolean' ? raw.nvcc_on_local_path : null,
    findings:Array.isArray(raw.findings) ? raw.findings.slice(0,12)
      .map(value=>cleanText(value,280)).filter(Boolean) : [],
  }
}

async function localJson(url,{measure=false,deadline=4500,limit=4096}={}) {
  const controller=new AbortController()
  const timeout=setTimeout(()=>controller.abort(),deadline)
  try {
    const headers={Accept:'application/json'}
    if (measure) headers['X-PerformancePilot-Measure']='1'
    const response=await fetch(url,{
      method:'GET',cache:'no-store',credentials:'same-origin',redirect:'error',
      headers,signal:controller.signal,
    })
    if (!response.ok) throw new Error('Lokale Anfrage fehlgeschlagen.')
    const reader=response.body?.getReader()
    if (!reader) throw new Error('Antwort fehlt.')
    const decoder=new TextDecoder('utf-8',{fatal:true})
    let size=0
    const chunks=[]
    try {
      for (;;) {
        const {done,value}=await reader.read()
        if (done) break
        size+=value.byteLength
        if (size>limit) {
          controller.abort()
          throw new Error('Antwort zu groß.')
        }
        chunks.push(decoder.decode(value,{stream:true}))
      }
      chunks.push(decoder.decode())
      return JSON.parse(chunks.join(''))
    } finally {
      reader.releaseLock()
    }
  } finally {
    clearTimeout(timeout)
  }
}

function updateHealth(state,label,version,detail) {
  el('pp-health-status').dataset.state=state
  text('pp-health-status',label)
  text('pp-health-version',version)
  text('pp-health-detail',detail)
}

async function checkHealth() {
  if (checking) return
  checking=true
  el('pp-health-refresh').disabled=true
  updateHealth('loading','Wird geprüft','Unbekannt','Statusabfrage läuft.')
  try {
    const result=await localJson('/api/health')
    const version=cleanText(result?.version,80)
    if (result?.status!=='ok' || result.app!=='performancepilot-ai' || version===null) {
      throw new Error('Ungültiger Laufzeitstatus.')
    }
    updateHealth('online','Lokaler Dienst erreichbar',version,
      'PerformancePilot AI hat geantwortet. Es wurde keine Systemmessung gestartet.')
  } catch {
    updateHealth('unavailable','Verbindung nicht bestätigt','Unbekannt',
      'Keine gültige Antwort vom lokalen Dienst. Öffne PerformancePilot AI über start.bat und prüfe den Status erneut.')
  } finally {
    checking=false
    el('pp-health-refresh').disabled=false
  }
}

function sourceLabel(source) {
  return source==='live' ? 'Live-Messung' : 'Fiktive Demo'
}

function showGPU(gpus) {
  const list=el('pp-gpu-list')
  list.replaceChildren()
  if (gpus===null || !gpus.length) {
    text('pp-gpu-state',gpus===null ? 'Die NVIDIA-Abfrage ist nicht verfügbar.'
      : 'Diese Abfrage meldet keine NVIDIA-GPU.')
    return
  }
  text('pp-gpu-state','')
  for (const gpu of gpus) {
    const item=document.createElement('article')
    const heading=document.createElement('h4')
    const listItems=document.createElement('dl')
    listItems.className='metrics'
    heading.textContent=gpu.name ?? 'Unbekanntes NVIDIA-Gerät'
    for (const [label,value] of [
      ['Treiber',gpu.driver ?? missing],['Auslastung',unit(gpu.utilization,'%')],
      ['Grafikspeicher belegt',capacity(gpu.memoryUsed)],['Grafikspeicher gesamt',capacity(gpu.memoryTotal)],
      ['Temperatur',unit(gpu.temperature,'°C')],
    ]) {
      const row=document.createElement('div')
      const term=document.createElement('dt')
      const datum=document.createElement('dd')
      term.textContent=label
      datum.textContent=value
      row.append(term,datum)
      listItems.append(row)
    }
    item.append(heading,listItems)
    list.append(item)
  }
}

function clearComparison() {
  el('pp-comparison').hidden=true
  el('pp-compare').setAttribute('aria-expanded','false')
}

function updateActions() {
  el('pp-measure-live').disabled=measuring
  el('pp-demo-load').disabled=measuring
  el('pp-demo-load').textContent=activeSource==='demo' ? 'Nächste fiktive Demo laden' : 'Fiktive Demo öffnen'
  el('pp-compare').disabled=measuring || activeSource===null || snapshots[activeSource].length<2
}

function publish(snapshot) {
  const source=snapshot.source
  snapshots[source].push(snapshot)
  if (snapshots[source].length>2) snapshots[source].shift()
  activeSource=source
  clearComparison()
  el('pp-result').hidden=false
  el('pp-result-source').dataset.source=source
  text('pp-result-source',sourceLabel(source))
  const time=el('pp-snapshot-time')
  time.textContent=timeLabel(snapshot.time)
  if (snapshot.time===null) time.removeAttribute('datetime')
  else time.setAttribute('datetime',snapshot.time)
  text('pp-cpu-percent',unit(snapshot.cpu,'%'))
  text('pp-logical-cpu',unit(snapshot.cores,''))
  text('pp-ram-available',capacity(snapshot.ramAvailable))
  text('pp-ram-total',capacity(snapshot.ramTotal))
  text('pp-disk-free',capacity(snapshot.diskFree))
  text('pp-disk-total',capacity(snapshot.diskTotal))
  text('pp-cuda-driver',snapshot.cuda ?? missing)
  text('pp-nvcc',snapshot.nvcc===null ? missing : snapshot.nvcc ? 'Gefunden' : 'Nicht gefunden')
  showGPU(snapshot.nvidia)
  const findings=el('pp-findings')
  findings.replaceChildren()
  for (const message of snapshot.findings.length ? snapshot.findings : ['Keine zusätzlichen Hinweise gemeldet.']) {
    const item=document.createElement('li')
    item.textContent=message
    findings.append(item)
  }
  updateActions()
}

function measurementStatus(message,state) {
  el('pp-measure-status').dataset.state=state
  text('pp-measure-status',message)
}

async function measureLive() {
  if (measuring) return
  measuring=true
  updateActions()
  measurementStatus('Die lokale Messung läuft …','loading')
  try {
    const result=await localJson('/api/diagnostics',{measure:true,deadline:10000,limit:48000})
    const snapshot=cleanSnapshot(result,'live')
    if (snapshot.time===null) throw new Error('Messzeitpunkt fehlt.')
    if (snapshots.live.some(previous=>previous.time===snapshot.time)) {
      measurementStatus('Dieselbe Stichprobe wurde erneut geliefert. Warte kurz, bevor du neu misst.','ready')
      return
    }
    publish(snapshot)
    measurementStatus(snapshots.live.length===2 ? 'Live-Messung geladen. Zwei Live-Stichproben lassen sich jetzt vergleichen.'
      : 'Live-Messung geladen. Starte eine weitere Live-Messung, um Werte zu vergleichen.','ready')
  } catch {
    measurementStatus(activeSource===null ? 'Keine gültige Live-Messung erhalten. Prüfe den lokalen Laufzeitstatus und versuche es erneut.'
      : 'Die Live-Messung war nicht verfügbar. Die bisherige Ansicht bleibt unverändert.','error')
  } finally {
    measuring=false
    updateActions()
  }
}

function loadDemo() {
  if (measuring) return
  const next=sampleSnapshots[demoIndex]
  demoIndex=(demoIndex+1)%sampleSnapshots.length
  publish(cleanSnapshot(next,'demo'))
  measurementStatus(snapshots.demo.length===2
    ? 'Fiktive Demo geladen. Zwei Demo-Stichproben lassen sich jetzt vergleichen.'
    : 'Fiktive Demo geladen. Lade das zweite Beispiel, um sie zu vergleichen.','ready')
}

function delta(before,after,suffix) {
  if (before===null || after===null) return 'Nicht vergleichbar'
  const difference=Math.round((after-before)*10)/10
  return deltaFormat.format(difference)+' '+suffix
}

function toggleComparison() {
  if (measuring || activeSource===null || snapshots[activeSource].length!==2) return
  const panel=el('pp-comparison')
  if (!panel.hidden) {
    clearComparison()
    return
  }
  const [first,second]=snapshots[activeSource]
  const reversed=first.time!==null && second.time!==null && Date.parse(first.time)>Date.parse(second.time)
  const [before,after]=reversed ? [second,first] : [first,second]
  text('pp-comparison-meta',sourceLabel(activeSource)+' · Älter: '+timeLabel(before.time)+' · Neuer: '+timeLabel(after.time))
  text('pp-delta-cpu',delta(before.cpu,after.cpu,'Prozentpunkte'))
  text('pp-delta-ram',before.ramTotal!==null && before.ramTotal===after.ramTotal
    ? delta(before.ramAvailable,after.ramAvailable,'MiB') : 'Nicht vergleichbar')
  text('pp-delta-disk',before.diskTotal!==null && before.diskTotal===after.diskTotal
    ? delta(before.diskFree,after.diskFree,'MiB') : 'Nicht vergleichbar')
  panel.hidden=false
  el('pp-compare').setAttribute('aria-expanded','true')
}

el('pp-health-refresh').addEventListener('click',checkHealth)
el('pp-measure-live').addEventListener('click',measureLive)
el('pp-demo-load').addEventListener('click',loadDemo)
el('pp-compare').addEventListener('click',toggleComparison)
updateActions()
checkHealth()
