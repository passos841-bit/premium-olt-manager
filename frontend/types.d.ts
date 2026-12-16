// Campos trocados com a API. Não persistir a sessão ou os dados do inventário no navegador.
export type Role = 'admin' | 'operator' | 'viewer'
export type Session = {username:string; role:Role; csrf:string; read_only:boolean}
export type OnuState = 'working' | 'LOS' | 'DyingGasp' | 'offline' | 'unknown'
export type TemplateId = 'veip-v1' | 'flow-v1' | 'flow-1ge-v1'
export type Device = {
  id:string; name:string; manufacturer:'ZTE'; model:'C300'; driver:'zte-c300'
  host:string; username:string; ssh_port:number; fingerprint:string; legacy:boolean
  enabled:boolean; interval:number; optical_interval:number; timeout:number; max_onus:number
  optical_class:string; rx_limit:number; delta_limit:number
}
export type Olt = Device & {
  status:'online' | 'offline' | 'unknown'; last_sync:string | null
  syncing:boolean; last_attempt:string | null; error:string | null
  optical_interval:number; last_optical:string | null
  progress?:Progress; impact?:Impact
}
export type SignalClass = 'normal' | 'critical' | 'not_queried' | 'unavailable'
export type Progress = {
  total:number; detailed:number; remaining:number; batch:number; rx_read:number
  signal:Record<SignalClass, number>; cycles_left:number; eta_seconds:number; lap_seconds:number
}
type CycleCost = {runs:number; failed:number; avg_seconds:number | null; max_seconds:number | null; avg_commands:number | null; last_at:string | null}
export type Impact = {state:CycleCost; optical:CycleCost; busy_percent:number}
export type Address = {olt_id:string; rack:number; pon:string; serial:string}
export type Pending = Address & {stale:boolean}
export type Plan = Address & {
  shelf:number; slot:number; onu_id:number; name:string; description:string; model:string
  user_vlan:number; vlan:number; upload:string; download:string; template:TemplateId
}
export type Simulation = {commands:string[]; read_only:boolean; message:string}
export type Optical = {
  olt_rx?:number | null; olt_tx?:number | null; onu_rx?:number | null; onu_tx?:number | null
  up_loss?:number | null; down_loss?:number | null
}
export type Onu = Address & Optical & {
  onu_id:number; name?:string; model:string; physical_model?:string; description?:string
  user_vlan?:number; vlan?:number; services?:{vlan:number; user_vlan:number; service_port:number}[]
  upload?:string; download?:string; template?:TemplateId; admin?:string; omcc?:string; config?:string
  state:OnuState; last_state?:OnuState; stale:boolean; present?:boolean; updated_at:string
  optical_stale?:boolean; optical_at?:string; config_at?:string
  rx_dbm?:number; rx_at?:string; signal_class?:SignalClass
}
export type EventSample = Optical & {
  kind:'optical' | 'availability' | 'state'; at:string; serial?:string; pon?:string
  state?:OnuState | 'online'; total?:number | null; online?:number | null
}
export type RxPeriod = '24h' | '7d' | '30d' | '90d' | '1y'
export type RxEventKind = 'los' | 'dying_gasp' | 'offline' | 'recovery' | 'critical' | 'critical_recovered' | 'change'
/** Resposta de GET rx. Instantes em UTC. Ausência de ponto é falta de leitura; LOS vem em outages. */
export type RxSeries = {
  period:RxPeriod; resolution:'raw' | 'hour' | '6h' | 'day'; since:string; until:string
  gap_seconds:number; rx_limit:number
  points:{t:string; n:number; avg:number; min:number; max:number}[]
  events:{at:string; kind:RxEventKind; rx?:number | null; prev?:number | null}[]
  outages:{kind:'los' | 'dying_gasp' | 'offline'; at:string; to:string | null}[]
}
export type Options = {
  ids:number[]
  models:{name:string; on_port:number; on_olt:number; combos:{template:TemplateId; upload:string; download:string; vlan:number; user_vlan:number; count:number}[]}[]
  vlans:{vlan:number; count:number; on_port:number; user_vlans:number[]; templates:TemplateId[]}[]
  upload:{name:string; count:number}[]; download:{name:string; count:number}[]
}
export type OperationState = 'preview' | 'approved' | 'executing' | 'authorized' | 'failed' | 'partial' | 'uncertain' | 'rejected' | 'cancelled' | 'expired' | 'resolved'
export type OperationSummary = {op_id:string; olt_id:string; serial:string; pon:string; onu_id:number; state:OperationState; actor:string; approver:string | null; created_at:string; updated_at:string}
export type Verification = {checked:boolean; registered:boolean; configured:boolean; template:boolean; gpon_state:string; onu_rx:number | null; internet:'nao_verificada'; at?:string}
export type Operation = OperationSummary & {
  plan:Plan; commands_hash:string; warnings:string[]; executable:boolean; released:boolean; release_until:number | null
  register_commands:string[]; service_commands:string[]
  events:{seq:number; at:string; actor:string; step:string; outcome:string; detail:string}[]
  result:{message?:string; verification?:Verification; preservation?:{preserved:number; others:string[]; changed:number; at:string}; reconciliation?:Verification; internet_attested?:{by:string; at:string; note:string}}
}
export type Scoped<T> = T & {olt_id:string}
export type Overview = {
  simulated:boolean; read_only:boolean; olts:Olt[]; onus:Onu[]; pending:Pending[]
  cards:Scoped<{rack:number; shelf:number; slot:number; configured:string; actual:string; ports:number; status:string}>[]
  ports:Scoped<{rack:number; pon:string; admin:'enabled' | 'disabled' | 'unknown'}>[]
  models:Scoped<{name:string}>[]
  profiles:Scoped<{name:string; direction:'up' | 'down'}>[]
  vlans:Scoped<{vlan:number; configured:boolean; used:boolean}>[]
  templates:{id:TemplateId; name:string; description:string}[]
  alarms:Scoped<{at:string; kind:string; serial?:string; pon?:string; message:string; severity:'critical' | 'warning'; resolved_at:string | null}>[]
  history:Scoped<EventSample>[]
  backups:{name:string; at:string; size:number; verified:boolean}[]
  audit?:{at:string; actor:string; action:string; detail:string}[]
  users?:{username:string; role:Role; active:boolean}[]
}
export type ReplaceState = 'preview' | 'approved' | 'executing' | 'completed' | 'failed' | 'partial' | 'uncertain' | 'recovery' | 'rejected' | 'cancelled' | 'expired' | 'resolved'
export type ReplacementSummary = {op_id:string; olt_id:string; serial:string; pon:string; onu_id:number; state:ReplaceState; actor:string; approver:string | null; created_at:string}
export type Replacement = ReplacementSummary & {
  commands_hash:string; commands:Record<'deprovision' | 'register' | 'service',string[]>
  backup:{serial:string; pon:string; onu_id:number; model:string; name:string; template:TemplateId; vlan:number; user_vlan:number
    upload:string; download:string; registration:string; interface:string[]; omci:string[]; gpon_state:string; onu_rx:number | null; taken_at:string}
  released:boolean; release_until:number | null; executable:boolean; simulated:boolean
  result:{message?:string; verification?:{gpon_state:string; onu_rx:number | null}; preservation?:{preserved:number; others:string[]; changed:number; at:string}; reconciliation?:{situation:string; at:string}}
  events:{seq:number; at:string; actor:string; step:string; outcome:string; detail:string}[]
}
export type ReplaceJob = {job_id:string; kind:'backup' | 'confirm' | 'check' | 'execute' | 'authorize'; olt_id:string; state:'running' | 'done' | 'failed'
  step:string; done:number; total:number; seconds:number; op_id:string | null; error:string | null}
