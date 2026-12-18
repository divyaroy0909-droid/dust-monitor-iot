import mongoose from 'mongoose';
export async function connectDb(uri=process.env.MONGODB_URI){if(!uri)throw new Error('MONGODB_URI is missing');await mongoose.connect(uri);console.log('[db] connected:',mongoose.connection.name)}
export const dbReady=()=>mongoose.connection.readyState===1;
export const dbState=()=>['disconnected','connected','connecting','disconnecting'][mongoose.connection.readyState]??'unknown';
