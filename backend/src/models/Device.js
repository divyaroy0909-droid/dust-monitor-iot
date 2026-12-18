import mongoose from 'mongoose';
const schema = new mongoose.Schema({
  owner: {type:mongoose.Schema.Types.ObjectId, ref:'User', required:true, index:true},
  deviceId: {type:String, required:true, trim:true},
  name: {type:String, default:'Dust Monitor'},
  lastSeenAt: Date
},{timestamps:true});
schema.index({owner:1,deviceId:1},{unique:true});
export const Device = mongoose.model('Device',schema);
