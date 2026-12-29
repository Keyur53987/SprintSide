'use strict';
window.createAllocationView = ({api, report, showPlan}) => {
    const root = document.getElementById('allocation-root');
    let epoch = 0;
    const el = (tag, text = '', cls = '') => { const n = document.createElement(tag); n.textContent = text; if (cls) n.className = cls; return n; };
    const hours = n => n === null ? 'Unknown' : `${Math.round(n / 60 * 100) / 100} h`;
    const title = task => task.description.split('\n')[0];
    return {
        reset() { epoch++; root.replaceChildren(); },
        async open({projectId, workspaceId, role}) {
            const current = ++epoch, valid = () => current === epoch;
            const base = `/api/projects/${encodeURIComponent(projectId)}`;
            root.replaceChildren(el('p', 'Loading tasks and estimates…'));
            const [tasks, plans, history, people] = await Promise.all([
                api(base + '/estimates'), role === 'Admin' ? api(base + '/plans') : [],
                api(base + '/allocation/decisions'), api('/api/workspaces/' + encodeURIComponent(workspaceId) + '/members')
            ]);
            if (!valid()) return;
            root.replaceChildren(el('p', 'Compare owner and date recommendations using skills and recorded workload across projects. This preview makes no changes.', 'muted'));
            const form = el('form', '', 'card planning-section'); root.append(form);
            const localDate = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
            const first = new Date(), last = new Date(); last.setDate(first.getDate() + 13);
            for (const [name, title, value] of [['start', 'Start date', localDate(first)], ['end', 'Requested end date', localDate(last)]]) {
                const label = el('label', title), input = el('input'); input.type = 'date'; input.name = name; input.id = `allocation-${name}`;
                label.htmlFor = input.id; input.required = true; input.value = value; form.append(label, input);
            }
            const label = el('label', 'Select up to 40 tasks'), select = el('select');
            select.multiple = true; select.size = 8; select.name = 'tasks'; select.id = 'allocation-tasks'; label.htmlFor = select.id;
            tasks.filter(t => t.status !== 'Done').forEach(t => {
                const estimate = t.data ? `${hours(t.data.remaining_min_minutes)}–${hours(t.data.remaining_max_minutes)}` : 'Estimate missing';
                select.add(new Option(`#${t.task_id} ${title(t)} · ${estimate}`, String(t.task_id)));
            });
            Array.from(select.options).forEach(o => { o.selected = false; });
            const submit = el('button', 'Compare allocations', 'btn primary'); submit.type = 'submit';
            form.append(label, select, el('p', 'Use Ctrl/Cmd or Shift to select multiple tasks. Dates use each teammate’s local calendar; existing task deadlines also apply.', 'muted'), submit);
            const changes = el('div'), controls = new Map();
            form.insertBefore(changes, submit);
            select.addEventListener('change', () => {
                changes.replaceChildren(); controls.clear();
                for (const option of select.selectedOptions) {
                    const tid = Number(option.value), card = el('fieldset');
                    card.append(el('legend', option.textContent));
                    const owner = el('select'), ownerLabel = el('label', 'Preferred teammate');
                    owner.id = 'allocation-owner-' + tid; ownerLabel.htmlFor = owner.id;
                    owner.add(new Option('Recommend automatically', ''));
                    people.filter(p => p.role !== 'Viewer').forEach(p => owner.add(new Option(p.name, p.id)));
                    const move = el('input'), moveLabel = el('label', 'Review a new allocation for this task');
                    move.type = 'checkbox'; move.id = 'allocation-move-' + tid; moveLabel.htmlFor = move.id;
                    const due = el('input'), dueLabel = el('label', 'Proposed deadline (optional)');
                    due.type = 'date'; due.id = 'allocation-due-' + tid; dueLabel.htmlFor = due.id;
                    card.append(ownerLabel, owner, move, moveLabel, dueLabel, due);
                    changes.append(card); controls.set(tid, {owner, move, due});
                }
            });
            const output = el('div'); root.append(output);
            const decisions = el('section', '', 'card planning-section');
            decisions.append(el('h2', 'Project decisions'));
            const records = el('div');
            root.append(decisions);
            const renderHistory = (page, append = false) => {
                if (!append) records.replaceChildren();
                if (!page.decisions.length && !append) records.append(el('p', 'No project decisions recorded yet.', 'muted'));
                for (const decision of page.decisions) {
                    const card = el('article', '', 'card');
                    card.append(el('h3', decision.title),
                        el('p', `${decision.kind} · ${decision.actor_name} · ${new Date(decision.created_at * 1000).toLocaleString()}`, 'muted'),
                        el('p', decision.rationale));
                    const links = el('ul');
                    for (const task of decision.tasks) {
                        const row = decision.allocations.find(a => a.task_id === task.id);
                        links.append(el('li', `#${task.id} ${task.title}${row ? ` · ${row.name} · ${row.start} → ${row.end} (${row.timezone})` : ''}`));
                    }
                    for (const task of decision.previous || []) {
                        if (task.assignee_id) links.append(el('li', `Previous allocation for #${task.id}: ${task.daily.map(d => d.day).join(', ') || 'No reserved dates'} · Deadline ${task.due_date || 'Unset'}`));
                    }
                    if (links.children.length) card.append(links);
                    if (decision.plan_id) {
                        const plan = el('button', 'Open linked delivery plan', 'btn');
                        plan.type = 'button';
                        plan.addEventListener('click', async () => {
                            try { await showPlan(decision.plan_id); }
                            catch (error) { if (valid()) report(error.message); }
                        });
                        card.append(plan);
                    }
                    records.append(card);
                }
                if (page.next_cursor) {
                    const more = el('button', 'Load older decisions', 'btn');
                    more.type = 'button';
                    more.addEventListener('click', async () => {
                        more.disabled = true;
                        try {
                            const older = await api(base + '/allocation/decisions?before=' + encodeURIComponent(page.next_cursor));
                            if (valid()) { more.remove(); renderHistory(older, true); }
                        } catch (error) { if (valid()) report(error.message); }
                        finally { more.disabled = false; }
                    });
                    records.append(more);
                }
            };
            if (role === 'Admin') {
                const decisionForm = el('form');
                const field = (caption, control, name) => {
                    const label = el('label', caption); control.id = `decision-${name}`; control.name = name;
                    label.htmlFor = control.id;
                    decisionForm.append(label, control);
                    return control;
                };
                const kind = field('Decision type', el('select'), 'kind');
                ['Scope', 'Staffing', 'Schedule', 'Technical'].forEach(value => kind.add(new Option(value, value)));
                const decisionTitle = field('What was decided?', el('input'), 'title');
                decisionTitle.required = true; decisionTitle.maxLength = 160;
                const rationale = field('Why?', el('textarea'), 'rationale');
                rationale.required = true; rationale.maxLength = 4000;
                const plan = field('Published delivery plan (optional)', el('select'), 'plan');
                plan.add(new Option('None', ''));
                plans.filter(p => p.status === 'Published').forEach(p => plan.add(new Option(p.title, p.id)));
                const affected = field('Affected tasks (optional, up to 40)', el('select'), 'tasks');
                affected.multiple = true; affected.size = 4;
                tasks.forEach(t => affected.add(new Option(`#${t.task_id} ${title(t)}`, String(t.task_id))));
                const save = el('button', 'Record decision', 'btn'); save.type = 'submit';
                decisionForm.append(save); decisions.append(decisionForm);
                let requestId, lastBody;
                decisionForm.addEventListener('submit', async event => {
                    event.preventDefault(); save.disabled = true;
                    try {
                        const task_ids = Array.from(affected.selectedOptions).map(o => Number(o.value));
                        if (task_ids.length > 40) throw new Error('Select up to 40 affected tasks.');
                        const body = {kind: kind.value, title: decisionTitle.value.trim(), rationale: rationale.value.trim(),
                            plan_id: plan.value || null, task_ids};
                        const key = JSON.stringify(body);
                        if (lastBody !== key) { requestId = crypto.randomUUID(); lastBody = key; }
                        await api(base + '/allocation/decisions', {method: 'POST', body: {...body, request_id: requestId}});
                        if (!valid()) return;
                        decisionForm.reset(); lastBody = undefined;
                        const page = await api(base + '/allocation/decisions');
                        if (valid()) renderHistory(page);
                    } catch (error) { if (valid()) report(error.message); }
                    finally { save.disabled = false; }
                });
            }
            decisions.append(records);
            renderHistory(history);
            form.addEventListener('submit', async event => {
                event.preventDefault(); submit.disabled = true;
                output.replaceChildren();
                try {
                    const task_ids = Array.from(select.selectedOptions).map(o => Number(o.value));
                    if (!task_ids.length || task_ids.length > 40) throw new Error('Select between 1 and 40 tasks.');
                    const body = {start: form.elements.start.value, end: form.elements.end.value, task_ids};
                    body.owners = {}; body.reschedule_ids = []; body.deadlines = {};
                    for (const [tid, values] of controls) {
                        if (values.owner.value) body.owners[tid] = values.owner.value;
                        if (values.move.checked) body.reschedule_ids.push(tid);
                        if (values.due.value) body.deadlines[tid] = values.due.value;
                    }
                    const result = await api(base + '/allocation/preview', {method: 'POST', body});
                    if (!valid()) return;
                    output.replaceChildren();
                    output.append(el('h2', `Preview: ${result.start} → ${result.end}`), el('p', `Generated ${new Date(result.generated_at * 1000).toLocaleString()}. Recalculate after changing workload or calendars.`, 'muted'));
                    const assumptions = el('details', '', 'card planning-section'); assumptions.append(el('summary', 'How to read these scenarios'));
                    for (const note of result.notes) assumptions.append(el('p', note, 'muted'));
                    output.append(assumptions);
                    if (result.other_unassigned_tasks) output.append(el('p', `${result.other_unassigned_tasks} other unfinished tasks have no assigned teammate. Their eventual staffing may change this result.`));
                    for (const [key, heading] of [['upper_estimate', 'Upper effort scenario'], ['lower_estimate', 'Lower effort scenario']]) {
                        const section = el('section', '', 'card planning-section'); section.append(el('h2', heading)); output.append(section);
                        for (const row of result[key]) {
                            const card = el('article', '', 'card');
                            card.append(el('h3', `#${row.task_id} ${result.task_titles[row.task_id]}`));
                            if (row.status === 'Proposed') {
                                card.append(el('p', `${row.name} · ${row.start} → ${row.end} (${row.timezone}) · ${hours(row.effort_minutes)}`));
                                const breakdown = el('details'), days = el('ul');
                                breakdown.append(el('summary', 'Daily allocation'), days);
                                for (const day of row.daily) days.append(el('li', `${day.day} · ${hours(day.minutes)}`));
                                card.append(breakdown);
                            } else card.append(el('p', 'Needs a decision before scheduling'));
                            card.append(el('p', row.reason));
                            const details = el('details'); details.append(el('summary', 'Compare teammates'));
                            const list = el('ul'); details.append(list);
                            for (const c of row.candidates) list.append(el('li', `${c.name}: ${c.reason}${c.available_minutes === null ? '' : ` Available: ${hours(c.available_minutes)}; shortfall: ${hours(c.shortfall_minutes)}.`}`));
                            card.append(details); section.append(card);
                        }
                    }
                    const proposed = result.upper_estimate.filter(row => row.status === 'Proposed');
                    if (role === 'Admin' && proposed.length) {
                        const approval = el('form', '', 'card planning-section');
                        const reason = el('textarea');
                        reason.id = 'allocation-approval-rationale'; reason.required = true; reason.maxLength = 4000;
                        const reasonLabel = el('label', 'Reason for accepting these assignments');
                        reasonLabel.htmlFor = reason.id;
                        const approve = el('button', `Approve upper-effort allocation (${proposed.length})`, 'btn primary');
                        approve.type = 'submit';
                        approval.append(reasonLabel, reason,
                            el('p', 'Approval saves the shown assignments, working dates and any proposed deadlines. Rescheduling requires every selected task to fit.', 'muted'), approve);
                        output.append(approval);
                        let requestId, lastReason;
                        approval.addEventListener('submit', async event => {
                            event.preventDefault(); approve.disabled = true; submit.disabled = true;
                            try {
                                const rationale = reason.value.trim();
                                if (lastReason !== rationale) { requestId = crypto.randomUUID(); lastReason = rationale; }
                                await api(base + '/allocation/approve', {method: 'POST', body: {
                                    ...body, preview_token: result.preview_token, request_id: requestId, rationale
                                }});
                                if (!valid()) return;
                                const status = el('p', `Approved and reserved capacity for ${proposed.length} assignments.`);
                                status.setAttribute('role', 'status');
                                output.replaceChildren(status);
                                const page = await api(base + '/allocation/decisions');
                                if (valid()) renderHistory(page);
                            } catch (error) { if (valid()) report(error.message); }
                            finally { approve.disabled = false; submit.disabled = false; }
                        });
                    }
                } catch (error) { if (valid()) report(error.message); }
                finally { submit.disabled = false; }
            });
        }
    };
};
