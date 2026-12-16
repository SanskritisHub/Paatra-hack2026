const fs=require('node:fs')
const key=()=>require('node:crypto').randomBytes(32).toString('hex')
fs.writeFileSync('.env',fs.readFileSync('.env.example','utf8')+'JWT_SECRET='+key()+'\nDB_PASSWORD='+key()+'\n',{flag:'wx',mode:0o600})
