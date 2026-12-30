'use strict';
window.createDeliveryView=({api,report})=>{
    const root=document.getElementById('delivery-root');
    let epoch=0, request=0, timer=null, fieldId=0;
    const el=(tag,text='',cls='')=>{const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n;};
    const split=s=>s.split(/[,\n]/).map(x=>x.trim()).filter(Boolean);
    function field(parent,name,label,value='',type='text',choices=null){
        const wrap=el('div'),lab=el('label',label),input=el(choices?'select':type==='textarea'?'textarea':'input');
        input.name=name;input.id=`delivery-field-${++fieldId}`;lab.htmlFor=input.id;
        if(choices)choices.forEach(([value,text])=>input.add(new Option(text,value)));
        else if(type!=='textarea')input.type=type;
        if(type==='number'){input.min='0';input.step='any';}
        if(!choices&&['text','textarea'].includes(type))input.maxLength=2000;
        input.value=value??'';if(choices?.length&&input.selectedIndex<0)input.selectedIndex=0;
        if(type==='checkbox')input.checked=!!value;
        wrap.append(lab,input);parent.append(wrap);return input;
    }
    function action(label,fn,primary=false){
        const b=el('button',label,`btn ${primary?'primary':'secondary'}`);b.type='button';
        b.addEventListener('click',async()=>{b.disabled=true;try{await fn();}catch(e){report(e.message);}finally{b.disabled=false;}});return b;
    }
    const formValues=form=>Object.fromEntries(new FormData(form));
    return {
        reset(){epoch++;request++;clearTimeout(timer);root.replaceChildren();},
        async open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker=false,planId=''}){
            const current=++epoch,valid=()=>current===epoch;clearTimeout(timer);
            const pbase=`/api/projects/${encodeURIComponent(projectId)}`,wbase=`/api/workspaces/${encodeURIComponent(workspaceId)}`;
            root.replaceChildren(el('p','Loading delivery plans…'));
            const [plans,reqs,meetState,firstMeetings]=await Promise.all([api(pbase+'/plans'),api(pbase+'/requirements'),api(wbase+'/meet'),api(pbase+'/meetings?limit=50')]);
            if(!valid())return;
            const editable=['Admin','Member'].includes(role),lead=role==='Admin';
            root.replaceChildren(el('p','Review client requirements, resolve uncertainties, then approve an engineering plan. Use Team allocation to review staffing and working dates for published tasks.','muted'));
            if(sharedWorker)root.append(el('p','Prototype processing pauses while this free hosting instance is asleep. Opening SprintSide resumes queued work and transcript checks.','review-warning'));
            const list=el('section','','card');list.append(el('h2','Delivery plans'));root.append(list);
            const selector=field(list,'plan-choice','Select plan',planId,'text',[['','Choose a plan'],...plans.map(p=>[p.id,`${p.title} · ${p.status}`])]);
            const detail=el('div');
            list.append(action('Refresh plans',()=>this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker,planId:selector.value})),detail);
            const create=el('details','','card planning-section');create.append(el('summary','Start a delivery plan'));root.append(create);
            if(editable){
                const form=el('form'),controls=el('fieldset');form.append(controls);create.append(form);
                field(controls,'title','Plan title').required=true;
                const meetings=firstMeetings.meetings;
                let before=firstMeetings.next_cursor;
                while(before&&valid()&&meetings.length<200){const page=await api(pbase+'/meetings?'+new URLSearchParams({limit:50,before}));meetings.push(...page.meetings);before=page.next_cursor;}
                if(!valid())return;
                field(controls,'meeting_id','Meeting source (optional)','','text',[['','Use a brief instead'],...meetings.map(m=>[m.id,`${m.title} · ${m.meeting_date}`])]);
                const brief=field(controls,'brief','Client request / project brief (leave blank when selecting a meeting)','','textarea');brief.maxLength=100000;
                const selectedReq=field(controls,'requirement_ids','Existing requirements to use as context (select up to 20)','','text',reqs.filter(r=>!['Archived','Out of scope'].includes(r.data.status)).map(r=>[r.id,r.data.title]));
                selectedReq.multiple=true;selectedReq.size=4;Array.from(selectedReq.options).forEach(o=>{o.selected=false;});
                const save=el('button','Create draft','btn primary');save.type='submit';controls.append(save);
                let requestKey='',lastBody='';
                form.addEventListener('submit',async event=>{
                    event.preventDefault();save.disabled=true;
                    try{
                        const v=formValues(form),body={title:v.title,brief:v.brief,meeting_id:v.meeting_id||null,requirement_ids:Array.from(selectedReq.selectedOptions).map(o=>o.value)};
                        const serialized=JSON.stringify(body);if(serialized!==lastBody){requestKey=crypto.randomUUID();lastBody=serialized;}
                        const p=await api(pbase+'/plans',{method:'POST',body:{request_id:requestKey,...body}});
                        if(!valid())return;
                        if(!Array.from(selector.options).some(o=>o.value===p.id))selector.add(new Option(`${p.title} · ${p.status}`,p.id));
                        selector.value=p.id;create.open=false;renderPlan(p);report('Plan draft saved. Generate requirements when AI is enabled.');
                    }catch(e){if(valid())report(e.message);}finally{save.disabled=false;}
                });
            }else create.append(el('p','A workspace contributor can create plan drafts.'));

            async function openPlan(id,pollCount=0){
                clearTimeout(timer);const seq=++request;
                if(!id){detail.replaceChildren(el('p','Choose a plan or start a new one.'));return;}
                const p=await api(`${pbase}/plans/${id}`);if(!valid()||seq!==request)return;
                renderPlan(p,pollCount);
            }
            function renderPlan(p,pollCount=0){
                if(!valid()||selector.value!==p.id)return;
                clearTimeout(timer);detail.replaceChildren();
                const option=Array.from(selector.options).find(o=>o.value===p.id);
                if(option)option.textContent=`${p.title} · ${p.status}`;
                detail.append(el('h3',p.title),el('p',`${p.status} · Revision ${p.version}`,'eyebrow'));
                if(p.error)detail.append(el('p',p.error,'review-warning'));
                const source=el('details');source.append(el('summary','Original source'));source.append(el('pre',p.source_text,'source-text'));detail.append(source);
                detail.append(action('Refresh this plan',()=>openPlan(p.id)));
                if(p.status==='Published')detail.append(action('Review changes to published work',async()=>{
                    await window.renderDeliveryChanges({api,report,parent:detail,projectId,plan:p,admin:lead,
                        valid:()=>valid()&&selector.value===p.id&&detail.isConnected});
                }));
                detail.append(action('Review history',async()=>{
                    const rows=await api(`${pbase}/plans/${p.id}/history`);if(!valid()||selector.value!==p.id)return;
                    const history=el('section');history.append(el('h3','Plan history'));
                    rows.forEach(r=>{
                        const line=el('div');line.append(el('p',`Revision ${r.version} · ${r.status} · ${new Date(r.created_at*1000).toLocaleString()}`));
                        line.append(action('Read revision',async()=>{
                            const version=await api(`${pbase}/plans/${p.id}/history/${r.version}`);if(!valid())return;
                            const content=el('section');content.append(el('h4','Requirements and work in this revision'));
                            version.data.requirements.forEach(item=>content.append(el('p',`${item.key} · ${item.title}: ${item.outcome}${item.included?'':' · Excluded'}`)));
                            version.data.tasks.forEach(item=>content.append(el('p',`${item.key} · ${item.title} · ${item.required_role} · ${item.remaining_min_minutes/60}–${item.remaining_max_minutes/60} h · Acceptance: ${item.acceptance}`)));
                            version.data.questions.forEach(q=>content.append(el('p',`${q.text} · ${q.answer||'Unanswered'}`)));line.append(content);
                        }));history.append(line);
                    });detail.append(history);
                }));
                if(p.status==='Queued'||p.status==='Running'){
                    if(editable)detail.append(action('Cancel generation',async()=>{
                        const result=await api(`${pbase}/plans/${p.id}/cancel`,{method:'POST',body:{version:p.version}});if(valid())renderPlan(result);
                    }));
                    detail.append(el('p','Waiting for background processing. This page checks for a result for up to two minutes; you can return later.','muted'));
                    if(pollCount<24)timer=setTimeout(()=>openPlan(p.id,pollCount+1).catch(e=>{if(valid())report(e.message);}),5000);
                    return;
                }
                if(['Draft','Failed'].includes(p.status)&&editable){
                    const generate=action(p.stage==='tasks'?'Retry technical planning':'Generate requirements',async()=>{
                        const result=await api(`${pbase}/plans/${p.id}/generate`,{method:'POST',body:{version:p.version}});if(valid()){renderPlan(result);report('Generation queued. The result will be saved for review.');}
                    },true);generate.disabled=!aiEnabled;detail.append(generate);
                    if(!aiEnabled)detail.append(el('p','AI generation is disabled on this installation. Saved drafts and published plans remain available.','muted'));
                }
                const data=structuredClone(p.data),form=el('form'),controls=el('fieldset');
                const reviewing=['Requirements review','Plan review'].includes(p.status);
                controls.disabled=!editable||!reviewing;form.append(controls);detail.append(form);
                const requirementsEditable=p.status==='Requirements review';
                const reqSection=el('section');reqSection.append(el('h3','Client requirements'));controls.append(reqSection);
                data.requirements.forEach((r,i)=>{
                    const card=el('details','','meeting-card');card.open=i===0||!r.title;
                    card.append(el('summary',`${r.key} · ${r.title||'New requirement'} · ${r.basis}${r.included?'':' · Excluded'}`));reqSection.append(card);
                    if(requirementsEditable){
                        field(card,`r${i}_title`,'Requirement title',r.title);
                        field(card,`r${i}_outcome`,'Desired outcome',r.outcome,'textarea');
                        field(card,`r${i}_acceptance`,'Acceptance conditions',r.acceptance,'textarea');
                        field(card,`r${i}_basis`,'Basis',r.basis,'text',['Explicit','Derived'].map(x=>[x,x]));
                        field(card,`r${i}_source_quote`,'Exact source passage (required for explicit requirements)',r.source_quote,'textarea');
                        field(card,`r${i}_rationale`,'Technical inference / rationale',r.rationale,'textarea');
                        field(card,`r${i}_included`,'Include in plan',r.included,'checkbox');
                        field(card,`r${i}_exclusion_reason`,'Reason if excluded',r.exclusion_reason);
                    }else{
                        card.append(el('p',r.title),el('p',r.outcome),el('p',`Acceptance: ${r.acceptance||'Needs clarification'}`));
                        if(r.source_quote)card.append(el('blockquote',r.source_quote,'evidence-quote'));
                        if(r.rationale)card.append(el('p',r.rationale,'muted'));
                    }
                });
                const taskSection=el('section');taskSection.append(el('h3','Derived engineering work'));controls.append(taskSection);
                data.tasks.forEach((t,i)=>{
                    const card=el('details','','meeting-card');card.open=i===0||!t.title;
                    card.append(el('summary',`${t.key} · ${t.title||'New engineering task'} · ${t.required_role} · ${t.remaining_min_minutes/60}–${t.remaining_max_minutes/60} h`));taskSection.append(card);
                    field(card,`t${i}_title`,'Task title',t.title);field(card,`t${i}_description`,'Engineering work',t.description,'textarea');
                    field(card,`t${i}_acceptance`,'Acceptance criteria',t.acceptance,'textarea');
                    field(card,`t${i}_requirement_keys`,'Requirement references',t.requirement_keys.join(', '));
                    field(card,`t${i}_required_role`,'Required delivery role',t.required_role);field(card,`t${i}_required_skills`,'Required skills',t.required_skills.join(', '));
                    field(card,`t${i}_minimum`,'Minimum remaining hours',t.remaining_min_minutes/60,'number');field(card,`t${i}_maximum`,'Maximum remaining hours',t.remaining_max_minutes/60,'number');
                    field(card,`t${i}_estimate_basis`,'Estimate basis and uncertainty',t.estimate_basis,'textarea');
                    field(card,`t${i}_depends_on`,'Prerequisite task references',t.depends_on.join(', '));
                    if(editable&&p.status==='Plan review')card.append(action('Remove this proposed task',()=>{
                        const updated=readEdits();updated.tasks=updated.tasks.filter(item=>item.key!==t.key);
                        updated.tasks.forEach(item=>{item.depends_on=item.depends_on.filter(key=>key!==t.key);});
                        renderPlan({...p,data:updated,clientDirty:true});
                    }));
                });
                const questionSection=el('section');questionSection.append(el('h3','Clarifications'));controls.append(questionSection);
                data.questions.forEach((q,i)=>{
                    const card=el('article','','meeting-card');card.append(el('p',`${q.text}${q.blocking?' · Blocking':''}`));
                    field(card,`q${i}_answer`,'Reviewer answer',q.answer,'textarea');questionSection.append(card);
                });
                const assumptions=el('section');assumptions.append(el('h3','Assumptions to review'));data.assumptions.forEach(a=>assumptions.append(el('p',a)));detail.append(assumptions);
                if(p.missing_coverage.length&&p.status==='Plan review')detail.append(el('p',`Requirements without tasks: ${p.missing_coverage.join(', ')}`,'review-warning'));
                function readEdits(){
                    const v=formValues(form),updated=structuredClone(data);
                    if(requirementsEditable)updated.requirements.forEach((r,i)=>{
                        ['title','outcome','acceptance','basis','source_quote','rationale','exclusion_reason'].forEach(k=>{r[k]=v[`r${i}_${k}`];});r.included=!!v[`r${i}_included`];
                    });
                    updated.tasks.forEach((t,i)=>{
                        ['title','description','acceptance','required_role','estimate_basis'].forEach(k=>{t[k]=v[`t${i}_${k}`];});
                        ['requirement_keys','required_skills','depends_on'].forEach(k=>{t[k]=split(v[`t${i}_${k}`]);});
                        t.remaining_min_minutes=Math.round(Number(v[`t${i}_minimum`])*60);t.remaining_max_minutes=Math.round(Number(v[`t${i}_maximum`])*60);
                    });
                    updated.questions.forEach((q,i)=>{q.answer=v[`q${i}_answer`];});return updated;
                }
                if(reviewing&&editable){
                    if(requirementsEditable)detail.append(action('Add a missing requirement',()=>{
                        const updated=readEdits();let key=1;while(updated.requirements.some(r=>r.key===`R${key}`))key++;
                        updated.requirements.push({key:`R${key}`,title:'',outcome:'',acceptance:'',basis:'Derived',source_quote:'',rationale:'',included:true,exclusion_reason:''});
                        renderPlan({...p,data:updated,clientDirty:true});
                    }));
                    else detail.append(action('Add engineering work',()=>{
                        const updated=readEdits();let key=1;while(updated.tasks.some(t=>t.key===`T${key}`))key++;
                        updated.tasks.push({key:`T${key}`,title:'',description:'',acceptance:'',requirement_keys:[],required_role:'',required_skills:[],remaining_min_minutes:60,remaining_max_minutes:120,estimate_basis:'',depends_on:[]});
                        renderPlan({...p,data:updated,clientDirty:true});
                    }));
                    const save=el('button','Save review edits','btn primary');save.type='submit';controls.append(save);
                    form.addEventListener('submit',async event=>{event.preventDefault();save.disabled=true;try{
                        const result=await api(`${pbase}/plans/${p.id}`,{method:'PUT',body:{version:p.version,data:readEdits()}});if(valid()){renderPlan(result);report('Plan review edits saved.');}
                    }catch(e){if(valid())report(e.message);}finally{save.disabled=false;}});
                    if(lead){
                        const ack=field(detail,'acknowledge','I reviewed the assumptions, open questions and provisional estimates',false,'checkbox');
                        detail.append(action(requirementsEditable?'Approve requirements and plan engineering work':'Approve and publish tasks',async()=>{
                            if(!ack.checked)throw new Error('Review and acknowledge the assumptions before approval.');
                            if(p.clientDirty||JSON.stringify(readEdits())!==JSON.stringify(data))throw new Error('Save your review edits before approving.');
                            const result=await api(`${pbase}/plans/${p.id}/${requirementsEditable?'approve-requirements':'publish'}`,{method:'POST',body:{version:p.version,acknowledge_assumptions:true}});if(valid()){renderPlan(result);report(requirementsEditable?'Requirements approved; technical planning queued.':'Plan published. Its tasks are now on the project board.');}
                        },true));
                    }else detail.append(el('p','A workspace Admin approves requirements and publishes the engineering plan.','muted'));
                }
                if(p.status==='Published')detail.append(el('p',`${p.published_tasks.length} linked tasks currently exist on the project board. Review their required roles and effort under Project & team.`));
            }
            selector.addEventListener('change',()=>openPlan(selector.value).catch(e=>report(e.message)));
            if(selector.value)await openPlan(selector.value);
            if(!valid())return;
            const intake=el('section','','card planning-section');intake.append(el('h2','Google Meet intake'));root.append(intake);
            intake.append(action('Refresh meeting intake',()=>this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker})));
            intake.append(el('p','Connect the same Google account you use for SprintSide, then map a Meet link to this project. Available transcripts will be shared with this workspace and become plan drafts. SprintSide does not join or record meetings.','muted'));
            if(!meetState.enabled)intake.append(el('p','Google Meet integration has not been configured on this installation.','review-warning'));
            if(editable){
                const connect=action(meetState.connected?'Reconnect Google Meet':'Connect Google Meet',async()=>{
                    const result=await api(wbase+'/meet/connect',{method:'POST',body:{}});if(valid())location.assign(result.url);
                });connect.disabled=!meetState.enabled;intake.append(connect);
                if(meetState.connected)intake.append(action('Disconnect my Meet account',async()=>{
                    if(!confirm('Stop your mappings and disconnect Google Meet? Previously imported project records remain.'))return;
                    await api(wbase+'/meet/disconnect',{method:'POST',body:{}});if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                }));
                if(meetState.connected&&meetState.enabled){
                    const form=el('form'),controls=el('fieldset');form.append(controls);intake.append(form);
                    field(controls,'title','Meeting / series title').required=true;field(controls,'meeting_url','Google Meet link').required=true;
                    const discovered=el('div');intake.append(discovered);
                    intake.append(action('Find recent Google Meet meetings',async()=>{
                        const result=await api(wbase+'/meet/recent',{method:'POST',body:{}});
                        if(!valid())return;
                        discovered.replaceChildren(el('p',result.meetings.length ? 'Choose a meeting to map to this project.' : 'No recent conferences are accessible to this account.'));
                        for(const meeting of result.meetings)discovered.append(action(`${meeting.meeting_code} · ${meeting.start} · ${meeting.ended?'Ended':'In progress'}`,async()=>{
                            form.elements.meeting_url.value='https://meet.google.com/'+meeting.meeting_code;
                            form.elements.title.value='Client meeting '+meeting.meeting_code;
                        }));
                        if(result.has_more)discovered.append(el('p','Showing five recent conferences. You can also enter a Meet link directly.','muted'));
                    }));
                    field(controls,'since','Import available transcripts from',new Date().toLocaleDateString('en-CA'),'date').required=true;
                    const save=el('button','Map meeting to this project','btn primary');save.type='submit';controls.append(save);
                    form.addEventListener('submit',async e=>{e.preventDefault();save.disabled=true;try{
                        await api(pbase+'/meet-mappings',{method:'POST',body:formValues(form)});if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                    }catch(error){if(valid())report(error.message);}finally{save.disabled=false;}});
                }
            }
            meetState.mappings.filter(m=>m.project_id===projectId).forEach(m=>{
                const card=el('article','','meeting-card');card.append(el('h3',m.title),el('p',`${m.meeting_code} · ${m.status}`));
                card.append(el('p',m.last_sync ? `Last attempt ${new Date(m.last_sync*1000).toLocaleString()} · Consecutive failures ${m.failures}` : 'Waiting for the first sync','muted'));
                if(m.error)card.append(el('p',m.error,'review-warning'));
                if(editable&&(lead||m.owner_id===userId))card.append(action('Retry meeting sync',async()=>{
                    await api(`${wbase}/meet-mappings/${m.id}/retry`,{method:'POST',body:{}});if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                }));
                if(m.active&&editable&&(lead||m.owner_id===userId))card.append(action('Stop this mapping',async()=>{
                    await api(`${wbase}/meet-mappings/${m.id}/stop`,{method:'POST',body:{}});if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                }));intake.append(card);
            });
            const imported=await api(pbase+'/meet-imports');
            if(!valid())return;
            for(const source of imported){
                const card=el('article','','meeting-card');
                card.append(el('h3',source.title),el('p',source.transcript_name,'muted'));
                if(lead)card.append(action('Delete unused imported source',async()=>{
                    if(!confirm('Delete this imported transcript and its unpublished plans?'))return;
                    await api(`${pbase}/meet-imports/${source.meeting_id}`,{method:'DELETE'});
                    if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                }));
                intake.append(card);
            }
            const agent=await api(pbase+'/meeting-agent');
            if(!valid())return;
            const agentSection=el('section','','card planning-section');
            agentSection.append(el('h2','SprintSide meeting agent'),
                el('p',agent.worker_available?'Self-hosted meeting worker is online.':'The self-hosted meeting worker is offline.','muted'),
                el('p','The agent requests normal admission, posts a recording notice and captures audio for local transcription. The organizer must arrange participant permissions.','muted'));
            root.append(agentSection);
            if(lead){
                const form=el('form'),controls=el('fieldset');form.append(controls);
                field(controls,'title','Agent meeting title').required=true;
                field(controls,'meeting_url','Meeting URL for the agent').required=true;
                const start=field(controls,'scheduled_at','Agent start time','','datetime-local');start.required=true;
                const duration=field(controls,'max_minutes','Maximum recording minutes',30,'number');duration.min='1';duration.max='120';duration.step='1';duration.required=true;
                const consent=field(controls,'consent','I confirm organizer permission and required participant notice',false,'checkbox');consent.required=true;
                const submit=el('button','Schedule SprintSide agent','btn primary');submit.type='submit';submit.disabled=!agent.worker_available;controls.append(submit);
                let requestId,lastBody;
                form.addEventListener('submit',async e=>{
                    e.preventDefault();submit.disabled=true;
                    try{
                        const values=formValues(form);
                        const body={title:values.title,meeting_url:values.meeting_url,
                            scheduled_at:new Date(values.scheduled_at).toISOString(),max_minutes:Number(values.max_minutes),consent_confirmed:consent.checked};
                        const content=JSON.stringify(body);
                        if(content!==lastBody){requestId=crypto.randomUUID();lastBody=content;}
                        await api(pbase+'/meeting-agent',{method:'POST',body:{...body,request_id:requestId}});
                        if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                    }catch(error){if(valid())report(error.message);}finally{submit.disabled=!agent.worker_available;}
                });
                agentSection.append(form);
            }
            agentSection.append(action('Refresh agent status',()=>this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker})));
            for(const run of agent.runs){
                const card=el('article','','meeting-card');
                card.append(el('h3',run.title),el('p',`${run.status} · ${run.meeting_code} · ${new Date(run.scheduled_at*1000).toLocaleString()}`));
                card.append(el('p',`Last update ${new Date(run.updated_at*1000).toLocaleString()}`,'muted'));
                if(run.data.error)card.append(el('p',run.data.error,'review-warning'));
                if(run.data.transcription)card.append(el('p',run.data.transcription,'muted'));
                if(run.cancel_requested&&run.status!=='Cancelled')card.append(el('p','Stop requested. Waiting for the worker to confirm.'));
                if(run.data.plan_id)card.append(action('Review agent meeting draft',async()=>this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker,planId:run.data.plan_id})));
                if(lead&&!['Completed','Failed','Cancelled'].includes(run.status))card.append(action('Stop meeting agent',async()=>{
                    await api(`${pbase}/meeting-agent/${run.id}/stop`,{method:'POST',body:{}});
                    if(valid())await this.open({projectId,workspaceId,role,userId,aiEnabled,sharedWorker});
                }));
                agentSection.append(card);
            }
        }
    };
};
