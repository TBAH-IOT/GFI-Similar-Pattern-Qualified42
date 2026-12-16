(function(root,factory){
  const api=factory();
  if(typeof module==='object' && module.exports) module.exports=api;
  else root.GFIQualifiedConfigurations=api;
})(typeof window==='object'?window:this,function(){
  'use strict';
  const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function model(data,symbol,tf){
    const frame=data?.qualification;
    if(!frame)return null;
    const configs=frame.configs||[];
    const stamp=data.qualification_as_of?new Date(data.qualification_as_of).toISOString().slice(0,16).replace('T',' '):'—';
    const note=frame.status==='frozen_baseline'
      ? 'BTC dùng bộ cấu hình gốc đã cố định. Tỷ lệ dưới đây là số liệu baseline.'
      : 'Kiểm định lịch sử đến '+stamp+' UTC. '+(frame.low_sample_configs?frame.low_sample_configs+' cấu hình ít mẫu. ':'')+
        'Được phép quét khi gate live còn hiệu lực. Kiểm tra thêm net sau phí; qualification không dùng net làm gate. Cần theo dõi tiếp sau activation.';
    const rows=configs.map(c=>'<tr><td>'+escape(c.display_name||c.name.replaceAll('_',' '))+
      '</td><td>'+escape(c.method)+'</td><td>≥'+(100*c.threshold).toFixed(0)+'%</td><td>'+
      (c.validation_samples??'—')+(c.low_sample?' <span class="low-sample">Ít mẫu</span>':'')+
      '</td><td>'+(100*c.win_rate).toFixed(2)+'%</td><td class="'+(c.mean_net_return!=null && c.mean_net_return<=0?'nonpositive-net':'')+'">'+
      (c.mean_net_return==null?'—':(100*c.mean_net_return).toFixed(3)+'%')+
      '</td><td>'+c.risk_multiplier.toFixed(2)+' × chiều cao</td></tr>').join('');
    return {heading:symbol+' · '+tf+' · Cấu hình qua bộ lọc',count:configs.length+' cấu hình',
      note:configs.length?note:'Chưa có cấu hình đạt tiêu chí cho coin và khung này.',rows};
  }
  function render(data,symbol,tf){
    const node=document.getElementById('qualified-configurations'),view=model(data,symbol,tf);
    node.hidden=!view;
    if(!view)return;
    for(const [id,key] of [['qualified-heading','heading'],['qualified-count','count'],['qualified-note','note']])
      document.getElementById(id).textContent=view[key];
    document.getElementById('qualified-rows').innerHTML=view.rows;
  }
  return {model,render};
});
