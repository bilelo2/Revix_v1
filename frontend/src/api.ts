export type User={id:number;username:string;name:string;role:string;must_change:number;permissions?:string[]};
export type Order={id?:number;numero?:string;versao?:number;data?:string;status:string;cliente_nome:string;cliente_tel:string;cliente_cep:string;cliente_num:string;cliente_bairro:string;cliente_rua:string;cliente_cidade:string;cliente_uf:string;veic_marca:string;veic_modelo:string;veic_placa:string;veic_cor:string;veic_km:string;defeito:string;diagnostico:string;pecas_lista:Item[];servicos_lista:Item[];fotos:string[];valor_pecas?:number;valor_servicos?:number;total?:number;subtotal?:number;desconto_tipo?:'valor'|'percentual';desconto_valor?:number;desconto_aplicado?:number;responsavel_id?:number|null};
export type Item={descricao:string;qtd:number;valor_unitario:number;total?:number};
export const emptyOrder:Order={status:'ORÇAMENTO',desconto_tipo:'valor',desconto_valor:0,cliente_nome:'',cliente_tel:'',cliente_cep:'',cliente_num:'',cliente_bairro:'',cliente_rua:'',cliente_cidade:'',cliente_uf:'',veic_marca:'',veic_modelo:'',veic_placa:'',veic_cor:'',veic_km:'',defeito:'',diagnostico:'',pecas_lista:[],servicos_lista:[],fotos:[]};
const TOKEN='bg-auth-token';
export const auth={get:()=>sessionStorage.getItem(TOKEN),set:(t:string)=>sessionStorage.setItem(TOKEN,t),clear:()=>sessionStorage.removeItem(TOKEN)};
export async function api<T=any>(path:string,options:RequestInit={}):Promise<T>{
 const response=await fetch('/api'+path,{...options,headers:{...(options.body?{'Content-Type':'application/json'}:{}),...(auth.get()?{'Authorization':'Bearer '+auth.get()}:{}),...(options.headers||{})}});
 if(!response.ok){let detail='Erro na solicitação';try{const j=await response.json();detail=typeof j.detail==='string'?j.detail:JSON.stringify(j.detail)}catch{}throw new Error(detail)}
 return response.json();
}

export const post = <T = any>(path: string, data: unknown): Promise<T> =>
  api<T>(path, {
    method: 'POST',
    body: JSON.stringify(data)
  });

export const put=(path:string,data:unknown)=>api(path,{method:'PUT',body:JSON.stringify(data)});
export const del=(path:string)=>api(path,{method:'DELETE'});
export const brl=(amount:number=0)=>new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(amount);
export const dateToday=()=>new Date().toLocaleDateString('pt-BR');
