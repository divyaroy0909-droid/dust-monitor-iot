export const SERVICE_UUID='6d757374-0000-4d6f-6e00-000000000000';
export const FRAME_UUID='6d757374-0001-4d6f-6e00-000000000001';
export const FRAME_LENGTH=11;
export const crc8=bytes=>{let crc=0;for(const b of bytes){crc^=b;for(let i=0;i<8;i++)crc=(crc&128)?((crc<<1)^7)&255:(crc<<1)&255;}return crc};
export function decodeFrame(payload){
 const b=payload instanceof Uint8Array?payload:new Uint8Array(payload.buffer,payload.byteOffset,payload.byteLength);
 if(b.length!==FRAME_LENGTH||b[0]!==0xa5||b[10]!==crc8(b.slice(0,10)))throw new Error('Invalid BLE frame or CRC');
 const signed=(b[5]|b[6]<<8)<<16>>16,gas=b[4]===255?null:b[4],rh=b[7]|b[8]<<8,flags=b[9];
 return {seq:b[1],dustUgm3:b[2]|b[3]<<8,gasPct:gas,tempC:signed===-32768?null:signed/100,rhPct:rh===65535?null:rh/100,warmingUp:!!(flags&1),gasValid:!!(flags&2),hex:Array.from(b,x=>x.toString(16).padStart(2,'0')).join(' ').toUpperCase()};
}
export class DustMonDevice{
 static get supported(){return typeof navigator!=='undefined'&&!!navigator.bluetooth}
 constructor(onStatus=()=>{}){this.device=null;this.characteristic=null;this.listeners=new Set();this.onStatus=onStatus;this.closed=false;this.retry=0;this.retryTimer=null}
 get deviceName(){return this.device?.name||'Dust Monitor'}
 onReading(fn){this.listeners.add(fn);return()=>this.listeners.delete(fn)}
 async requestAndConnect(){
  if(!DustMonDevice.supported)throw new Error('Web Bluetooth unavailable. Use Chrome or Edge on localhost/HTTPS.');
  this.closed=false;this.onStatus('choosing');
  this.device=await navigator.bluetooth.requestDevice({filters:[{namePrefix:'DustMon'}],optionalServices:[SERVICE_UUID]});
  this.device.addEventListener('gattserverdisconnected',()=>{this.characteristic=null;if(!this.closed){this.onStatus('disconnected');this.scheduleReconnect()}});
  return this.connect();
 }
 async connect(){
  this.onStatus('connecting');
  const server=await this.device.gatt.connect(),service=await server.getPrimaryService(SERVICE_UUID);
  const ch=await service.getCharacteristic(FRAME_UUID);
  ch.addEventListener('characteristicvaluechanged',e=>{try{const r=decodeFrame(e.target.value);this.retry=0;this.listeners.forEach(fn=>fn(r));this.onStatus('reading')}catch(err){this.onStatus('bad-frame',err.message)}});
  await ch.startNotifications();this.characteristic=ch;this.onStatus('connected',this.deviceName);return this.device;
 }
 scheduleReconnect(){if(this.retry>=6)return this.onStatus('reconnect-failed');const delay=Math.min(1500*2**this.retry++,20000);this.onStatus('reconnecting',delay);this.retryTimer=setTimeout(()=>{if(!this.closed)this.connect().catch(()=>this.scheduleReconnect())},delay)}
 async disconnect(){this.closed=true;clearTimeout(this.retryTimer);if(this.device?.gatt?.connected)this.device.gatt.disconnect();this.characteristic=null;this.onStatus('disconnected')}
}
