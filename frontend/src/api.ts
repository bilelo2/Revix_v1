export type User={id:number;username:string;name:string;role:string;must_change:number;permissions?:string[]};
export type Order={id?:number;numero?:string;versao?:number;data?:string;status:string;cliente_nome:string;cliente_tel:string;cliente_cep:string;cliente_num:string;cliente_bairro:string;cliente_rua:string;cliente_cidade:string;cliente_uf:string;veic_marca:string;veic_modelo:string;veic_placa:string;veic_cor:string;veic_km:string;defeito:string;diagnostico:string;pecas_lista:Item[];servicos_lista:Item[];fotos:string[];valor_pecas?:number;valor_servicos?:number;total?:number;subtotal?:number;desconto_tipo?:'valor'|'percentual';desconto_valor?:number;desconto_aplicado?:number;responsavel_id?:number|null};
export type Item={descricao:string;qtd:number;valor_unitario:number;total?:number};
export const emptyOrder:Order={status:'ORÇAMENTO',desconto_tipo:'valor',desconto_valor:0,cliente_nome:'',cliente_tel:'',cliente_cep:'',cliente_num:'',cliente_bairro:'',cliente_rua:'',cliente_cidade:'',cliente_uf:'',veic_marca:'',veic_modelo:'',veic_placa:'',veic_cor:'',veic_km:'',defeito:'',diagnostico:'',pecas_lista:[],servicos_lista:[],fotos:[]};
const TOKEN='bg-auth-token';
export const auth={get:()=>sessionStorage.getItem(TOKEN),set:(t:string)=>sessionStorage.setItem(TOKEN,t),clear:()=>sessionStorage.removeItem(TOKEN)};

// Development: Vite proxies /api to localhost:8000.
// Production: configure VITE_API_BASE_URL with the public HTTPS Railway origin
// (without /api). This is a public URL, never an API key or database secret.
const apiOrigin=(import.meta.env.VITE_API_BASE_URL||'').trim().replace(/\/+$/,'');
const API_BASE=apiOrigin?apiOrigin+'/api':'/api';

export async function api<T=any>(path:string,options:RequestInit={}):Promise<T>{
 let response:Response;
 try{
  response=await fetch(API_BASE+path,{...options,headers:{...(options.body?{'Content-Type':'application/json'}:{}),...(auth.get()?{'Authorization':'Bearer '+auth.get()}:{}),...(options.headers||{})}});
 }catch{
  throw new Error('Não foi possível conectar à API. Verifique a URL do backend e a configuração CORS.');
 }
 const contentType=response.headers.get('content-type')||'';
 if(!contentType.includes('application/json')){
  throw new Error('A API retornou uma resposta inesperada. Confira VITE_API_BASE_URL na Vercel (URL pública da Railway) e publique novamente.');
 }
 const body=await response.json();
 if(!response.ok){
  const detail=typeof body?.detail==='string'?body.detail:body?.detail?JSON.stringify(body.detail):'Erro na solicitação';
  if(response.status===401)throw new Error('Sessão não autorizada (401). Verifique o usuário e a senha ou entre novamente. '+detail);
  throw new Error(detail);
 }
 return body as T;
}
export const post = <T = any>(path: string, data: unknown): Promise<T> =>
  api<T>(path, {method:'POST',body:JSON.stringify(data)});
export const put=(path:string,data:unknown)=>api(path,{method:'PUT',body:JSON.stringify(data)});
export const del=(path:string)=>api(path,{method:'DELETE'});
export const brl=(amount:number=0)=>new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(amount);
export const dateToday=()=>new Date().toLocaleDateString('pt-BR');
