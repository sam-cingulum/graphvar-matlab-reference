function ref_g3(bctDir, gvDir, kitDir, outDir, part, role)
% G3 battery (R2026b): GraphVar 2.03a's own job path run in batch on the G3 kit (P2-11 v0.2b section 3 and section 6, H2; P2-10 section 1 to
% section 6 and section 8). Follows the spec wording only; the model for the structure is drivers/ref_p210.m (harness code written from spec).
% Inputs: kitDir/jobs.json and the set files it names (P2-11 section 3.1). Writes outDir/g3_<part>.jsonl, one JSON record per line: a begin
% record, then one record per job (P2-11 section 3.6); arrays of more than 4,096 words go to outDir/blobs as big-endian binary64.
% PART is the name of an entry of jobs.json "parts" (P2-11 section 3.2), or 'env' (H7, drivers/g3/part_env.m). ROLE ('clean' or 'probed', optional)
% makes the driver append one timing line per job (g3_record 'timing'; P2-11 section 3.6 item 6).
% What it does, in the order P2-11 section 6 (H2) lists:
%   1. path as P2-10 section 1.2: GraphVar's folders, then BCT 2019-03-03 in front of them, GraphVar's bundled BCT last.
%   2. driver duty (handover of 18 Dec): BEFORE any wrapper folder is on the path, P210O.<name> = str2func(name) for the 22 arm E wrapper names
%      of P2-11 section 1.4, small_world_propensity, community_louvain and the eleven names drivers/p210/wrapE and wrapG keep (P2-10 section 4).
%   3. wrapper folders (not for part fn, which calls the menu functions with no wrapper folder on the path, P2-11 section 3.8 point 1): in
%      front order g3/wrapE, p210/wrapE, g3/wrapG, p210/wrapG, g3/stubs, p210/stubs, then the common folders. Arm E and arm G are chosen by
%      the function name alone: no function name is in both arms (P2-11 section 1.5).
%   4. jobs: for each job of the part, in the part's order: g3_job. A job of mode 'engine-only' is skipped (P2-11 section 0, F14).
% No MATLAB command beyond this file is needed to run a part; the gate's release check is the workflow's, not this file's.
if nargin < 6, role = ''; end
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
out = fullfile(outDir, ['g3_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
here = fileparts(mfilename('fullpath'));
D = struct('g3', fullfile(here, 'g3'), 'g3stubs', fullfile(here, 'g3', 'stubs'), 'g3common', fullfile(here, 'g3', 'common'), ...
    'g3wrapE', fullfile(here, 'g3', 'wrapE'), 'g3wrapG', fullfile(here, 'g3', 'wrapG'), 'stubs', fullfile(here, 'p210', 'stubs'), ...
    'common', fullfile(here, 'p210', 'common'), 'wrapE', fullfile(here, 'p210', 'wrapE'), 'wrapG', fullfile(here, 'p210', 'wrapG'));
q = normalise_kit(jsondecode(fileread(fullfile(kitDir, 'jobs.json'))));
tmp = getenv('G3_WORK');
if isempty(tmp), tmp = fullfile(outDir, 'g3work'); end
ctx = struct('q', q, 'menu', q.menu, 'kit', kitDir, 'D', D, 'out', out, 'outDir', outDir, 'tmp', tmp, 'bct', bctDir, 'gv', gvDir, ...
    'part', part, 'role', role);
global P210 P210O G3LV workspacePath running %#ok<NUSED>
P210 = struct('J', 0, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'log', {{}}, 'dlg', {{}}, 'warn', {{}}, 'nwb', 0, 'arm', '', ...
    'guard_passed', 0, 'item_e', struct(), 'item_e_empty', struct());
G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
capture_originals(D);
addpath(D.g3, D.g3common, D.common, D.g3stubs, D.stubs);   % addpath puts its arguments in front in the order given
if ~strcmp(part, 'fn')
    addpath(D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG);
end
rehash;
if strcmp(part, 'env')
    if exist('part_env', 'file') ~= 2, error('g3:part:env', 'drivers/g3/part_env.m (H7) is not part of this build'); end
    part_env(ctx);
    return
end
prow = [];
for k = 1:numel(q.parts)
    if strcmp(q.parts{k}.name, part), prow = q.parts{k}; end
end
if isempty(prow), error('g3:part', 'the kit has no part named %s', part); end
if strcmp(prow.family, 'fn')
    g3_fn(ctx, prow);
    return
end
if ~isfolder(tmp), mkdir(tmp); end
for k = 1:numel(prow.jobs)
    job = find_job(q, prow.jobs{k});
    if strcmp(job.mode, 'engine-only'), continue; end
    g3_record('emit', out, outDir, g3_record('new', [job.id '-begin'], 'begin'));
    rec = g3_job(ctx, job);
    g3_record('emit', out, outDir, rec);
    if ~isempty(role), g3_record('timing', role, part, job.id, rec.notes.seconds_x1000 / 1000); end
end
if isfolder(tmp), rmdir(tmp, 's'); end
end

function capture_originals(D) %#ok<INUSD>
% P2-11 handover duty: handles to the original functions, taken before any wrapper folder is on the path (a handle keeps the file it
% resolved to). The 22 arm E wrapper names are those of P2-11 section 1.4.
global P210O
names = {'degrees_dir', 'strengths_dir', 'get_components', 'charpath_B', 'charpath_B_ecc', 'charpath_B_radius', 'charpath_B_diameter', ...
    'nodalpath_bin', 'matching_ind_Min', 'matching_ind_Mout', 'matching_ind_Mall', 'rich_club_bu2', 'rich_club_bd2', ...
    'cost_efficiency_relative_bin', 'charpath_W', 'nodalpath_wei', 'charpath_W_ecc', 'charpath_W_radius', 'charpath_W_diameter', ...
    'rich_club_wu2', 'rich_club_wd2', 'cost_efficiency_relative_wei', 'small_world_propensity', 'community_louvain', ...
    'randmio_und', 'modularity_louvain_und', 'modularity_louvain_QOut_und', 'modularity_louvain_und_sign', ...
    'modularity_louvain_QOut_und_sign', 'modularity_finetune_und_sign', 'modularity_finetune_QOut_und_sign', 'hneg_Louvain', ...
    'hpos_Louvain', 'hneg_Newman', 'hpos_Newman'};
P210O = struct();
for k = 1:numel(names)
    P210O.(names{k}) = str2func(names{k});
end
end

function job = find_job(q, id)
for k = 1:numel(q.jobs)
    if strcmp(q.jobs{k}.id, id), job = q.jobs{k}; return; end
end
error('g3:part:job', 'part lists job %s, which the kit does not have', id);
end

function q = normalise_kit(q)
% jsondecode gives a struct array for a homogeneous list of objects and a cell for another; the driver works on cells (and a struct array
% for the menu). Every list field named by P2-11 section 3.2 to section 3.4 is made a cell of strings, a row of numbers or a cell of structs.
q.menu = menu_table(rows(q.menu));
sn = fieldnames(q.sets);
for k = 1:numel(sn)
    q.sets.(sn{k}).subjects = rows(q.sets.(sn{k}).subjects);
end
J = rows(q.jobs);
for k = 1:numel(J)
    j = J{k};
    j.thresholds = strs(j.thresholds);
    j.subjects = double(j.subjects(:)');
    j.items.binary = rows(j.items.binary);
    j.items.weighted = rows(j.items.weighted);
    j.exclusions = strs(j.exclusions);
    if isempty(j.mask), j.mask = []; end
    if isempty(j.dynamic), j.dynamic = []; end
    J{k} = j;
end
q.jobs = J;
P = rows(q.parts);
for k = 1:numel(P)
    P{k}.jobs = strs(P{k}.jobs);
    if isfield(P{k}, 'calls'), P{k}.calls = strs(P{k}.calls); end
end
q.parts = P;
if isfield(q, 'fn_calls'), q.fn_calls = rows(q.fn_calls); end
end

function c = rows(x)
% a list of objects as a cell column of structs ({} for an empty list)
if isempty(x), c = {}; elseif iscell(x), c = x(:); else, c = num2cell(x(:)); end
end

function c = strs(x)
% a list of strings as a cell row of char ({} for an empty list; a single string is a one-element list)
if isempty(x), c = {}; elseif ischar(x), c = {x}; else, c = cellstr(x(:))'; end
end

function m = menu_table(r)
m = struct('list', {}, 'pos', {}, 'id', {}, 'fn', {}, 'arm', {}, 'cls', {});
for k = 1:numel(r)
    x = r{k};
    m(end + 1) = struct('list', x.list, 'pos', double(x.pos), 'id', x.id, 'fn', x.fn, 'arm', x.arm, 'cls', x.cls); %#ok<AGROW>
end
end
