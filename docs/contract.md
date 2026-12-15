# Contrato interno
Todos os campos são chaves JSON, ids de OLT são slugs (amaro). PON é string "1/8/1" (shelf/slot/port), rack int separado. Datas ISO 8601 UTC. Ausência = null. Perfis e modelos por nome. Dados de um snapshot de coleta (sem olt_id, adicionado na API pelo servidor):
- cards: [{rack,shelf,slot,configured,actual,ports,status}]
- ports: [{rack,pon,admin}] (admin enabled|disabled|unknown)
- models: [{name}]
- profiles: [{name,direction:"up"|"down",type,fbw,abw,mbw,sir,pir,cbs,pbs}]
- vlans: [{vlan:int,configured:bool,used:bool}]
- onus: [{rack,pon,onu_id:int,serial,model,physical_model,name,description,user_vlan:int,vlan:int,upload,download,template,admin,state,omcc,config,olt_rx,olt_tx,onu_rx,onu_tx,up_loss,down_loss,optical_at}] state working|LOS|DyingGasp|offline|unknown, dBm e dB números
- pending: [{pon,serial,rack}]
- templates são uma lista de objetos gerada na API [{id:"veip-v1"|"flow-v1"|"flow-1ge-v1",name,description}].
- plan = {olt_id,rack:int,shelf:int,slot:int,pon:"1/8/1",onu_id:int,serial,model,name,description,user_vlan:int,vlan:int,upload,download,template}
