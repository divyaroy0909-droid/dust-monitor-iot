import mongoose from 'mongoose';
const schema = new mongoose.Schema({
  owner: {type:mongoose.Schema.Types.ObjectId, ref:'User', required:true, index:true},
  deviceId: {type:String, required:true, index:true},
  dustUgm3: {type:Number, required:true, min:0, max:1500},
  gasPct: {type:Number, default:null, min:0, max:100},
  tempC: {type:Number, default:null, min:-40, max:85},
  rhPct: {type:Number, default:null, min:0, max:100},
  seq: {type:Number, required:true, min:0, max:255},
  warmingUp: {type:Boolean, default:false}
},{timestamps:true,versionKey:false});
schema.index({owner:1,deviceId:1,createdAt:-1});
export const Reading = mongoose.model('Reading',schema);
