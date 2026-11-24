/* Explicit assumptions only; no conversion of model probabilities or AI votes. */
let KELLY_REVISION=0;
function renderKellyPanel(result){
  const host=document.getElementById("kellyPanel");
  if(!host)return;
  const snapshot=result;
  KELLY_REVISION++;
  host.innerHTML=`<h3>凯利仓位推导 <span class="tag">单标的 · 未校准情景</span></h3>
    <p class="msg">先给出同一持有期的胜率与净盈亏幅度，再谈仓位。这里不读取估值“胜率”或专家投票。输入缺失时不报仓位。</p>
    <form id="kellyForm"><div class="kelly-fields">
      <label>盈利概率 p (%)<input name="win_probability" type="number" min="0" max="100" step="any" required placeholder="待估计"></label>
      <label>盈利情景净收益 u (%)<input name="gain" type="number" min="0.000001" max="1000" step="any" required placeholder="含分红、扣费用"></label>
      <label>亏损情景损失 l (%)<input name="loss" type="number" min="0.000001" max="100" step="any" required placeholder="用正数填写"></label>
      <label>共同持有期（月）<input name="horizon_months" type="number" min="1" max="120" step="1" required placeholder="同一收益区间"></label>
      <label>凯利系数 λ（风控假设）<select name="kelly_fraction"><option value="0.25">¼ 凯利</option><option value="0.5">½ 凯利</option><option value="1">完整凯利</option></select></label>
      <label>单标的仓位上限 (%)<input name="position_cap" type="number" min="0" max="100" step="any" value="10" required></label>
      <label>组合损失预算 (%)<input name="loss_budget" type="number" min="0" max="100" step="any" value="2" required></label>
    </div><label class="kelly-basis">输入依据<textarea name="basis" maxlength="1000" required placeholder="例如：某策略、某样本期、样本数、持有期、含费用的盈亏定义；主观判断请明确注明。"></textarea></label>
    <p class="msg">¼ 凯利、10% 上限和 2% 损失预算只是可修改的初始风控假设，不是对你的仓位建议。</p>
    <button type="submit" class="btn primary">按假设推导仓位</button> <button type="button" id="kellyExample" class="btn">填入教学示例</button></form>
    <div id="kellyOutput" aria-live="polite"><p class="msg">尚未计算。请提供假设与依据。</p></div>`;
  const form=host.querySelector("form"),out=host.querySelector("#kellyOutput");
  const make=(tag,text,cls)=>{const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n;};
  function clear(){
    KELLY_REVISION++;
    if(CURRENT!==snapshot)return;
    delete CURRENT.position_sizing;
    if(CURRENT.decision_map){CURRENT.decision_map.suggested_position_pct=null;renderDecisionMap(CURRENT);}
    out.replaceChildren(make("p","假设已改变，请重新计算。报告中的旧凯利结果已清除。","msg"));
    for(const id of ["expTrader","expDecision"]){const el=document.getElementById(id);if(el&&el.textContent.trim())el.replaceChildren(make("p","仓位假设已改变，需重新运行专家流程。","msg"));}
  }
  form.addEventListener("input",clear);
  host.querySelector("#kellyExample").onclick=()=>{
    const example={win_probability:55,gain:20,loss:20,horizon_months:12,kelly_fraction:.25,position_cap:10,loss_budget:2,basis:"教学示例：假设 12 个月有 55% 概率盈利 20%，否则亏损 20%。无历史样本支撑，不用于真实资金决策。"};
    for(const [key,value] of Object.entries(example))form.elements.namedItem(key).value=value;
    clear();
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    if(!form.reportValidity())return;
    clear();const request=++KELLY_REVISION;
    const input={};
    for(const key of ["win_probability","gain","loss","position_cap","loss_budget"])input[key]=Number(form.elements.namedItem(key).value)/100;
    input.kelly_fraction=Number(form.elements.namedItem("kelly_fraction").value);
    input.horizon_months=Number(form.elements.namedItem("horizon_months").value);
    input.basis=form.elements.namedItem("basis").value.trim();
    out.replaceChildren(make("p","正在推导…","msg"));
    try{
      const response=await fetch("/api/position/kelly",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(input)});
      const sizing=await response.json();
      if(request!==KELLY_REVISION||CURRENT!==snapshot)return;
      if(!response.ok)throw new Error(sizing.detail||"凯利计算失败");
      CURRENT.position_sizing=sizing;
      if(CURRENT.decision_map){CURRENT.decision_map.suggested_position_pct=sizing.position_pct;renderDecisionMap(CURRENT);}
      out.replaceChildren(make("h4","计算结果 · "+CURRENT.data.name),make("p",sizing.calibration,"msg"));
      const grid=make("div","","kelly-values");
      for(const [label,value] of [["完整凯利（无杠杆约束）",sizing.unlevered_full_kelly_pct],["分数凯利目标（约束前）",sizing.fractional_target_pct],["约束后情景仓位",sizing.position_pct],["所填亏损情景下组合损失",sizing.scenario_loss_pct]]){
        const box=make("div","","kpi");box.append(make("div",label,"label"),make("div",value.toFixed(2)+"%","val"));grid.append(box);
      }
      out.append(grid,make("p",sizing.formula,"kelly-math"),make("p",`代入：f* = ${input.win_probability} / ${input.loss} − (1 − ${input.win_probability}) / ${input.gain} = ${(sizing.raw_kelly_pct/100).toFixed(4)}；负值按零处理。`,"msg"),make("p",sizing.constraint,"msg"));
      out.append(make("p",`盈亏平衡胜率 ${(sizing.break_even_probability*100).toFixed(2)}%；该持有期内单标的期望净收益 ${(sizing.expected_asset_return*100).toFixed(2)}%。均由所填二项情景推导。`,"msg"));
      out.append(make("h4","如果判断错了"));
      for(const row of sizing.sensitivity)out.append(make("p",`${row.label} → 情景仓位 ${row.position_pct.toFixed(2)}%（胜率 ${(row.win_probability*100).toFixed(1)}%，亏损幅度 ${(row.loss*100).toFixed(1)}%）`,"msg"));
      out.append(make("p","依据："+input.basis,"msg"));
      for(const warning of sizing.warnings)out.append(make("p","· "+warning,"msg"));
      const link=make("a","凯利对数增长推导参考 ↗");if(/^https?:\/\//i.test(String(sizing.source||""))){link.href=sizing.source;link.target="_blank";link.rel="noopener noreferrer";out.append(link);}
    }catch(error){if(request===KELLY_REVISION&&CURRENT===snapshot)out.replaceChildren(make("p",error.message,"msg err"));}
  };
}
