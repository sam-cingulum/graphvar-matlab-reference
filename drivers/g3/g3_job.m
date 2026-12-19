function [rec, secs] = g3_job(ctx, job)
% G3 battery driver (P2-10 section 1 to section 4 and section 6; P2-11 section 3.4 and section 3.6). Follows the spec wording only; contains no
% copy of GraphVar code. Builds the workspace and the subject files of one job, sets the globals the wrappers read, runs CalcVars with the
% arguments GraphVar_calc builds (P2-10 section 1.1), and returns the record of everything the job left (section 3.6 items 1 to 7).
%   P2-10 section 1.2: globals workspacePath and running; Workspace.mat; the result folders (default/GraphVars, default/RandomizedShuffel); the
%     task tree of the real folder class; stubs for the progress window and the two dialogs (drivers/g3/stubs, drivers/p210/stubs).
%   P2-10 section 4 and P2-11 section 3.6 items 2 to 4: the job totals the wrappers write, set at the start of the job: global P210 (J, k and k',
%     depth, log, dialog log, guard_passed, item_e, item_e_empty); P210.cur stays UNSET (lead ruling 4 of 18 Dec: the driver cannot know which
%     item CalcVars is serving; the scorer attributes by input digest); global G3LV for the signed Louvain wrapper (section 3.6 item 3).
%   P2-11 section 3.4: the job's fields; the items sorted by position and turned into the four-cell function list (g3_lists); the answers
%     of the dialog stub are fixed by P2-10 section 6 and checked here, so that a different answer cannot be introduced silently.
%   P2-11 section 3.6 item 7: for SI1 (B M120, search_information_adapted) the count of NaN words outside the rows and columns of the removed
%     nodes (row sum 0) and the diagonal, for the evaluations on the original subjects and on the random networks of a static job without a
%     name collision; every other job gets available = 0.
% Files are written under ctx.tmp (on disk, never the system temporary folder) and the job's folder is removed at its end.
global P210 G3LV workspacePath running
q = ctx.q;
S = q.sets.(job.set);
rec = g3_record('new', job.id, 'job');
check_answers(job.answers);
if any(job.subjects < 1) || any(job.subjects > numel(S.subjects))
    error('g3:job:subject', 'job %s: subject numbers must be 1-based positions in the set (1 to %d)', job.id, numel(S.subjects));
end
wd = fullfile(ctx.tmp, regexprep(job.id, '[^A-Za-z0-9_-]', '_'));
if isfolder(wd), rmdir(wd, 's'); end
gvdir = fullfile(wd, 'results', 'default', 'GraphVars');
mkdir(gvdir);
mkdir(fullfile(wd, 'results', 'default', 'RandomizedShuffel'));
mkdir(fullfile(wd, 'subjects'));
brainSheet = 'brain.csv'; variableSheet = 'vars.csv'; %#ok<NASGU>
save(fullfile(wd, 'Workspace.mat'), 'brainSheet', 'variableSheet');
n = S.n;
nSub = numel(job.subjects);
files = cell(1, nSub);
subs = cell(1, nSub);
for k = 1:nSub
    sb = S.subjects{job.subjects(k)};
    subs{k} = g3_input('subject', ctx.kit, S, sb);
    files{k} = fullfile(wd, 'subjects', sb.file);   % the subject's .mat name as the kit gives it (P2-11 section 3.1)
    g3_input('mat', files{k}, S, subs{k});
end
P210 = struct('J', job.J, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'log', {{}}, 'dlg', {{}}, 'warn', {{}}, 'nwb', 0, 'arm', 'G3', ...
    'guard_passed', 0, 'item_e', struct(), 'item_e_empty', struct());
G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
workspacePath = wd;
running = 1;
fl = getFunctions(0);
bn = g3_lists(fl, ctx.menu, job.items.binary, 'B');
wn = g3_lists(fl, ctx.menu, job.items.weighted, 'W');
thr = str2double(job.thresholds(:)');
brain = ones(1, n);
if ~isempty(job.mask), brain = double(job.mask(:)'); end
dynStr = 'Summary: Variance over time';
if ~isempty(job.dynamic), dynStr = job.dynamic; end
nRand = job.n_random;
tasks = folder('All Tasks', 1, 1, { ...
    folder('Create Shuffeld Subjects', 1, nSub), ...
    folder('Thresholds', 1, numel(thr), { ...
        folder('Types', 0, 2, { folder('Thresholding Subject', 1, nSub), folder('Randomize Subject', 1, nSub * nRand) }), ...
        folder('Graph Function', 1, numel(bn) + numel(wn), { folder('Subject', 1, nSub + nRand * nSub) }) ...
    }) }).init();
rec.notes.kit = struct('profile', q.profile, 'seed_label', q.seed_label);
rec.notes.job = job.id;
rec.notes.family = job.family;
rec.notes.part = job.part;
rec.notes.J = job.J;
rec.notes.arm_map = arm_map(ctx.menu, job);
rec.notes.order = order_of(ctx.menu, job, bn, wn, fl);
rec.notes.contract = contracts(ctx, job, S, subs, bn, wn);
rec.notes.answers = job.answers;
rec.notes.exclusions = job.exclusions;
dfile = fullfile(wd, 'diary.txt');
diary(dfile); diary on;
lastwarn('');
rec.notes.res_set = 0;
t0 = tic;
try
    res = CalcVars(thr, job.threshold_type, brain, {bn, wn, {}, {}}, files, 'TaskPlaner', tasks, 'MatrixName', S.field, 'FilePos', [1 4], ...
        'DoRandom', job.do_random, 'nRandom', nRand, 'RandomFunction', {job.random_fn}, 'RandomIterations', job.random_iterations, ...
        'Smallworldness', job.smallworldness, 'randomForType', double(job.random_for_type(:)'), 'pValueField', 'PValMatrix', ...
        'TestAgainstRandom', 0, 'DoShuffelRandom', 0, 'NShuffelRandom', 0, 'Normalize', job.normalise, 'RandomRaw', {'random_shuffle'}, ...
        'RandomRawIter', 0, 'NoCorr', 1, 'InterimResult', 'default', 'weightAdjust_Thr', job.weight_rule, 'DynamicGraphVar', {dynStr}, ...
        'n_multislice', 1, 'n_alpha', 1);
    rec.outputs.res = double(res);
    rec.notes.res_set = 1;
catch err
    rec.error = g3_record('errs', err);
end
secs = round(1000 * toc(t0)) / 1000;   % lead ruling E2: seconds (and VmHWM, taken by g3_record 'timing') never enter the record
diary off;
[wmsg, wid] = lastwarn;
if isempty(wmsg) && isempty(wid) && ~isempty(P210.warn)
    wmsg = P210.warn{end}.text;
    wid = P210.warn{end}.id;
end
rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
rec.notes.warn_each = P210.warn;   % evidence only, never a scored word (lead, 18 Dec; P2-11 section 3.6 item 5)
rec.notes.stdout = g3_record('clip', g3_record('read', dfile), 6000);
rec.notes.dialogs = P210.dlg;
rec.notes.wraplog = g3_record('log', P210.log);
rec.notes.counts = [P210.kNet P210.kMeas];
rec.notes.lv = G3LV;
rec.notes.guard_passed = P210.guard_passed;
rec.notes.item_e = P210.item_e;
rec.notes.item_e_empty = P210.item_e_empty;
rec.notes.files = g3_record('collect', ctx.outDir, wd, job.id);
if isfile(fullfile(wd, 'results', 'default', 'Settings.mat'))
    Sg = load(fullfile(wd, 'results', 'default', 'Settings.mat'));
    rec.notes.settings = g3_record('enc', ctx.outDir, Sg.loc, job.id, 'loc');
else
    rec.notes.settings = 'absent';
end
rec.notes.si1 = si1_outcome(ctx, job, S, subs, wd);
if isfolder(wd), rmdir(wd, 's'); end
end

function check_answers(a)
% P2-10 section 6: negative-weights dialog Continue, zero-mean normalisation dialog Cancel, every other dialog Cancel (the stubs' fixed answers)
if ~(strcmp(a.neg_weights, 'Continue') && strcmp(a.zero_mean, 'Cancel') && strcmp(a.dynamic_prompt, 'Cancel'))
    error('g3:job:answers', 'the dialog stubs answer Continue, Cancel, Cancel (P2-10 section 6); the job asks for another answer');
end
end

function m = arm_map(menu, job)
% P2-11 section 3.6 item 1: for each of the job's items, the key "B:19" and its arm, copied from the kit's table
m = struct('ref', {}, 'arm', {});
for L = 1:2
    if L == 1, refs = job.items.binary; else, refs = job.items.weighted; end
    for k = 1:numel(refs)
        i = row_of(menu, refs{k}.list, refs{k}.pos);
        m(end + 1) = struct('ref', sprintf('%s:%d', refs{k}.list, refs{k}.pos), 'arm', menu(i).arm); %#ok<AGROW>
    end
end
end

function o = order_of(menu, job, bn, wn, fl)
% P2-11 section 3.6 item 1: the items in the order the driver passed them (menu order, binary list then weighted list)
o = struct('list', {}, 'pos', {}, 'fn', {}, 'id', {});
for L = 1:2
    if L == 1, names = bn; letter = 'B'; refs = job.items.binary; else, names = wn; letter = 'W'; refs = job.items.weighted; end
    col = fl{L};
    ps = sort(cellfun(@(r) r.pos, refs));
    for k = 1:numel(names)
        i = row_of(menu, letter, ps(k));
        o(end + 1) = struct('list', letter, 'pos', ps(k), 'fn', col{ps(k), 2}, 'id', menu(i).id); %#ok<AGROW>
    end
end
end

function i = row_of(menu, letter, pos)
i = find(strcmp({menu.list}, letter) & [menu.pos] == pos, 1);
if isempty(i), error('g3:job:menu', 'no menu row %s:%d', letter, pos); end
end

function c = contracts(ctx, job, S, subs, bn, wn)
% P2-11 section 3.6 item 1, field contract: what the driver measured on the matrices it hands the items, per (threshold, type, subject)
c = {};
types = [];
if ~isempty(bn), types(end + 1) = 1; end
if ~isempty(wn), types(end + 1) = 2; end
letters = 'BW';
for t = 1:numel(job.thresholds)
    for y = types
        for s = 1:numel(subs)
            e = struct('threshold', job.thresholds{t}, 'type', y, 'subject', job.subjects(s));
            try
                A = g3_input('matrix', subs{s}, job.thresholds{t}, job.threshold_type, job.mask, letters(y), job.weight_rule);
                m = g3_input('contract', A);
                e = catstruct(e, m);
            catch err
                e.error = g3_record('errs', err);
            end
            c{end + 1} = e; %#ok<AGROW>
        end
    end
end
end

function a = catstruct(a, b)
f = fieldnames(b);
for k = 1:numel(f), a.(f{k}) = b.(f{k}); end
end

function out = si1_outcome(ctx, job, S, subs, wd)
% P2-11 section 3.6 item 7 and K7: NaN words of an SI1 result outside the rows and columns of the removed nodes (row sum 0 of the input) and
% outside the diagonal. The input of an original subject is rebuilt by g3_input; the input of a random network is read from the randomiser's
% file. Only static jobs whose file names do not collide are read; a file the job did not reach is skipped.
out = struct('available', 0, 'evals', {{}}, 'total', 0);
i1 = find(strcmp({ctx.menu.id}, 'M120') & strcmp({ctx.menu.list}, 'B'), 1);
if isempty(i1) || isempty(job.items.binary) || ~any(cellfun(@(r) r.pos == ctx.menu(i1).pos, job.items.binary)), return; end
if ~isempty(job.dynamic) || any(strcmp(job.exclusions, 'name-collision')) || strcmp(S.kind, 'dynamic'), return; end
out.available = 1;
gv = fullfile(wd, 'results', 'default', 'GraphVars');
fn = ctx.menu(i1).fn;
for t = 1:numel(job.thresholds)
    T = num2str(str2double(job.thresholds{t}) * 10);
    f0 = fullfile(gv, sprintf('%s_%s_1.mat', fn, T));
    if isfile(f0)
        R0 = load(f0);
        for s = 1:numel(subs)
            A = g3_input('matrix', subs{s}, job.thresholds{t}, job.threshold_type, job.mask, 'B', job.weight_rule);
            out = add_eval(out, job.thresholds{t}, s, 0, A, R0.Result{s});
        end
    end
    fr = fullfile(gv, sprintf('%s_%s_1.mat', job.random_fn, T));
    if job.do_random && job.random_for_type(1) && isfile(fr)
        RN = load(fr);
        for r = 1:job.n_random
            fx = fullfile(gv, sprintf('%s_%s_1-rand%d.mat', fn, T, r));
            if ~isfile(fx), continue; end
            Rx = load(fx);
            for s = 1:numel(subs)
                out = add_eval(out, job.thresholds{t}, s, r, RN.Result{s, r, 1}, Rx.Result{s});
            end
        end
    end
end
end

function out = add_eval(out, thr, s, r, A, res)
n = size(A, 1);
extra = -1;
if isnumeric(res) && isequal(size(res), [n n])
    keep = sum(A, 2) > 0;
    sel = keep * keep.';
    sel(1:n + 1:end) = 0;
    extra = nnz(isnan(res) & logical(sel));
    out.total = out.total + extra;
end
out.evals{end + 1} = struct('threshold', thr, 'subject', s, 'random', r, 'si1_nan_extra', extra);
end
