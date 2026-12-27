import jwt from 'jsonwebtoken';
export function requireAuth(req,res,next){
  const token=(req.headers.authorization||'').replace(/^Bearer\s+/i,'');
  if(!token) return res.status(401).json({error:'Sign in required'});
  try { req.user={id:jwt.verify(token,process.env.JWT_SECRET).sub}; next(); }
  catch { return res.status(401).json({error:'Session expired. Please sign in again.'}); }
}
