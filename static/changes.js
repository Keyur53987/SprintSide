'use strict';
window.renderDeliveryChanges = async ({api, report, parent, projectId, plan, valid: isCurrent, admin}) => {
    const node = (tag, text = '') => { const n = document.createElement(tag); n.textContent = text; return n; };
    const base = `/api/projects/${encodeURIComponent(projectId)}/changes`;
    parent.querySelector('.delivery-changes')?.remove();
    const panel = node('section'); panel.className = 'card planning-section delivery-changes';
    parent.append(panel);
    const valid = () => isCurrent() && panel.isConnected;
    const run = (label, action) => {
        const button = node('button', label); button.className = 'btn'; button.type = 'button';
        button.addEventListener('click', async () => {
            button.disabled = true;
            try { await action(); } catch (error) { if (valid()) report(error.message); }
            finally { button.disabled = false; }
        });
        return button;
    };
    const field = (form, label, input, name) => {
        const lab = node('label', label); input.name = name; input.id = 'change-' + name;
        lab.htmlFor = input.id; form.append(lab, input); return input;
    };
    const refresh = async () => {
        const changes = await api(base);
        if (!valid()) return;
        panel.replaceChildren(node('h3', 'Changes to published work'));
        if (admin) {
            const form = node('form');
            const choice = field(form, 'Task to revise', node('select'), 'task');
            plan.published_tasks.forEach(t => choice.add(new Option(`Task #${t.id} · ${t.key}`, String(t.id))));
            const description = field(form, 'Revised work and acceptance conditions', node('textarea'), 'description');
            description.required = true; description.maxLength = 4000;
            const due = field(form, 'Revised deadline', node('input'), 'due'); due.type = 'date';
            const status = field(form, 'Revised status', node('select'), 'status');
            ['To Do', 'In Progress', 'Done'].forEach(s => status.add(new Option(s, s)));
            const reason = field(form, 'Reason for the change', node('textarea'), 'reason');
            reason.required = true; reason.maxLength = 4000;
            const related = field(form, 'Related project decisions (optional)', node('select'), 'decisions');
            related.multiple = true; related.size = 3;
            const history = await api(`/api/projects/${encodeURIComponent(projectId)}/allocation/decisions?limit=50`);
            if (!valid()) return;
            history.decisions.forEach(d => related.add(new Option(d.title, d.id)));
            let previous, taskRequest = 0, requestId, lastBody;
            const save = node('button', 'Propose revision'); save.type = 'submit'; save.className = 'btn primary';
            const loadTask = async () => {
                const seq = ++taskRequest; save.disabled = true; previous = undefined;
                if (!choice.value) return;
                const task = await api(`/api/projects/${encodeURIComponent(projectId)}/tasks/${choice.value}`);
                if (!valid() || seq !== taskRequest) return;
                previous = task; description.value = task.description; status.value = task.status;
                due.value = /^\d{4}-\d{2}-\d{2}$/.test(task.due_date) ? task.due_date : '';
                save.disabled = false;
            };
            choice.addEventListener('change', () => loadTask().catch(error => { if (valid()) report(error.message); }));
            form.append(save); panel.append(form);
            await loadTask();
            form.addEventListener('submit', async event => {
                event.preventDefault(); save.disabled = true;
                try {
                    if (!previous) throw new Error('Choose a task to revise.');
                    const fields = {};
                    if (description.value !== previous.description) fields.description = description.value;
                    if (status.value !== previous.status) fields.status = status.value;
                    const oldDate = /^\d{4}-\d{2}-\d{2}$/.test(previous.due_date) ? previous.due_date : '';
                    if (due.value !== oldDate) fields.due_date = due.value;
                    const body = {task_id: previous.id, reason: reason.value, fields,
                        decision_ids: Array.from(related.selectedOptions).map(o => o.value)};
                    const content = JSON.stringify(body);
                    if (lastBody !== content) { lastBody = content; requestId = crypto.randomUUID(); }
                    await api(base, {method: 'POST', body: {...body, request_id: requestId}});
                    if (valid()) await refresh();
                } catch (error) { if (valid()) report(error.message); }
                finally { save.disabled = false; }
            });
        }
        for (const change of changes.filter(c => c.plan_id === plan.id)) {
            const card = node('article'); card.className = 'card';
            card.append(node('h4', `Task #${change.task_id} · ${change.status}`), node('p', change.reason));
            const table = node('table'), head = node('tr');
            ['Field', 'Previous', 'Proposed'].forEach(text => head.append(node('th', text)));
            table.append(head);
            for (const name of Object.keys(change.fields)) {
                const row = node('tr');
                [name, change.before[name] || 'Unset', change.after[name] || 'Unset'].forEach((value, index) => {
                    const cell = node('td', value);
                    cell.dataset.label = ['Field', 'Previous', 'Proposed'][index];
                    row.append(cell);
                });
                table.append(row);
            }
            card.append(table);
            card.append(node('p', `Dependent tasks: ${change.impact.dependent_tasks.map(t => '#'+t.id).join(', ') || 'None'}`));
            const minutes = change.impact.reservations_to_release.reduce((sum, r) => sum + r.minutes, 0);
            card.append(node('p', `${minutes / 60} reserved hours will be released. Scope changes require a fresh effort estimate before allocation.`));
            if (change.impact.dependent_reservations.length) card.append(node('p', 'Dependent work has reservations. Review those allocations before creating a fresh proposal.'));
            change.decisions.forEach(d => card.append(node('p', `Linked decision: ${d.title} · ${d.rationale}`)));
            if (change.scope_acceptance) card.append(node('p', `Scope acceptance recorded by ${change.scope_acceptance.actor_name} for ${change.scope_acceptance.client_reference}. ${change.scope_acceptance.evidence}`));
            if (change.applied) card.append(node('p', `Applied by ${change.applied.actor_name} at ${new Date(change.applied.at * 1000).toLocaleString()}`));
            if (admin && change.status === 'Proposed') {
                const form = node('form');
                const client = field(form, 'Client or approval reference', node('input'), 'client-'+change.id);
                const evidence = field(form, 'Scope approval evidence', node('textarea'), 'evidence-'+change.id);
                client.required = evidence.required = true; client.maxLength = 200; evidence.maxLength = 4000;
                const save = node('button', 'Record client scope acceptance'); save.type = 'submit'; save.className = 'btn';
                form.append(save);
                form.addEventListener('submit', async event => {
                    event.preventDefault(); save.disabled = true;
                    try {
                        await api(base+'/'+change.id+'/accept-scope', {method: 'POST', body: {client_reference: client.value, evidence: evidence.value}});
                        if (valid()) await refresh();
                    } catch (error) { if (valid()) report(error.message); }
                    finally { save.disabled = false; }
                });
                card.append(form);
            }
            if (admin && change.status === 'Scope accepted') card.append(run('Approve impact and apply revision', async () => {
                if (!confirm('Apply the reviewed task revision and release its reserved capacity?')) return;
                await api(base+'/'+change.id+'/apply', {method: 'POST', body: {acknowledge_impact: true}});
                if (valid()) await refresh();
            }));
            if (admin && ['Proposed', 'Scope accepted'].includes(change.status)) card.append(run('Cancel revision', async () => {
                await api(base+'/'+change.id+'/cancel', {method: 'POST', body: {}});
                if (valid()) await refresh();
            }));
            panel.append(card);
        }
    };
    await refresh();
};
