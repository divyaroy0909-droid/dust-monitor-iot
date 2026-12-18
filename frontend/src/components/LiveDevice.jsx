import {useEffect,useRef,useState} from 'react';
import {DustMonDevice} from '../lib/dustmon-ble';
const API=import.meta.env.VITE_API_URL||'http://localhost:5000';
async function api(path,token,options={}){const r=await fetch(API+path,{...options,headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,...options.headers}});const data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.error||'Request failed');return data}
export default function LiveDevice({token,user,onLogout}){
 const dev=useRef(null),[status,setStatus]=useState('disconnected'),[deviceId,setDeviceId]=useState(''),[reading,setReading]=useState(null),[history,setHistory]=useState([]),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const load=async()=>{try{const d=await api('/api/devices',token);if(d.devices[0])setDeviceId(d.devices[0].deviceId);const h=await api('/api/readings?limit=30',token);setHistory(h.rows)}catch(e){setError(e.message)}};
 useEffect(()=>{load();const client=new DustMonDevice((s,d)=>{setStatus(s);if(s==='bad-frame')setError(d||'Invalid frame')});dev.current=client;
 const off=client.onReading(async r=>{setReading(r);setError('');try{await api('/api/ingest',token,{method:'POST',body:JSON.stringify({deviceId:client.deviceName,dustUgm3:r.dustUgm3,gasPct:r.gasPct,tempC:r.tempC,rhPct:r.rhPct,seq:r.seq,warmingUp:r.warmingUp})});}catch(e){setError(e.message)}});
 return()=>{off();client.disconnect()};},[token]);
 useEffect(()=>{if(status==='reading'){const t=setTimeout(load,1000);return()=>clearTimeout(t)}},[status]);
 const connect=async()=>{setBusy(true);setError('');try{const d=await dev.current.requestAndConnect();const id=d.name||'Dust Monitor';setDeviceId(id);await api('/api/devices/register',token,{method:'POST',body:JSON.stringify({deviceId:id,name:id})})}catch(e){setError(e.message)}finally{setBusy(false)}};
 const disconnect=()=>dev.current?.disconnect();
 const tiles=[['Dust',reading?.dustUgm3,'µg/m³'],['Gas response',reading?.gasPct,'%'],['Temperature',reading?.tempC,'°C'],['Humidity',reading?.rhPct,'%']];
 return <main className="portal"><header className="top"><div><div className="eyebrow">DUST MONITOR / CUSTOMER PORTAL</div><h1>Air quality overview</h1><p>Welcome, {user.name}. Connect your monitor to view live readings.</p></div><button className="ghost" onClick={onLogout}>Sign out</button></header>
 <section className="connect panel"><div><span className={'dot '+(status==='reading'||status==='connected'?'online':'')}/><b>{status==='reading'?'Receiving live data':status==='connected'?'Device connected':status}</b><p>{deviceId||'No device selected'} · Bluetooth LE</p></div><div className="actions"><button onClick={connect} disabled={busy||!DustMonDevice.supported}>{busy?'Connecting…':'Scan & connect device'}</button>{status!=='disconnected'&&<button className="ghost" onClick={disconnect}>Disconnect</button>}</div></section>
 {!DustMonDevice.supported&&<p className="notice">Web Bluetooth needs Chrome or Edge on localhost or HTTPS. It is not supported by Firefox or Safari.</p>}
 {error&&<p className="error">{error}</p>}
 <section className="tiles">{tiles.map(([label,value,unit])=><article className="tile" key={label}><span>{label}</span><strong>{value==null?'—':Number(value).toFixed(label==='Temperature'?1:0)} <small>{unit}</small></strong><em>{reading?'Latest BLE reading':'Waiting for device'}</em></article>)}</section>
 <section className="panel"><div className="sectionhead"><div><h2>Recent readings</h2><p>Saved to your account in MongoDB</p></div><button className="ghost" onClick={load}>Refresh</button></div><div className="tablewrap"><table><thead><tr><th>Time</th><th>Dust</th><th>Gas</th><th>Temp</th><th>Humidity</th></tr></thead><tbody>{history.map(x=><tr key={x._id}><td>{new Date(x.createdAt).toLocaleString()}</td><td>{x.dustUgm3} µg/m³</td><td>{x.gasPct??'—'}%</td><td>{x.tempC??'—'}°C</td><td>{x.rhPct??'—'}%</td></tr>)}{!history.length&&<tr><td colSpan="5">No readings saved yet. Connect your ESP32 to get started.</td></tr>}</tbody></table></div></section>
 <p className="foot">Prototype measurements are sensor readings, not certified regulatory measurements.</p></main>
}
