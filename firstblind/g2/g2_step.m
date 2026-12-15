function g2_step(role, step)
%G2_STEP  One step of the G2 firstblind (or its kit smoke): firstblind/g2-timing/g2_step.m with the firstblind's
%   kit (G2_KIT) and output folder (results/g2); the timing smoke's own copy is left as it was registered.
%   g2_step(ROLE, STEP) runs STEP's driver calls on the generated kit and records, after each call, its wall
%   time (tic/toc) and the process's peak resident memory (VmHWM from /proc/self/status). ROLE is 'clean' or
%   'probed': the paired session (gate/session) calls this inside graph_session_clean / graph_session_probed, in the
%   battery's own MATLAB process, exactly as it calls a battery.
%
%   STEP is <family>_<n>, n = 268 or 379:
%     c    ref_phase1 'construct' on base/ (the full construction cross)
%     mb   ref_phase1 'construct' then 'g1measures' on mb/  (binary measures)
%     mw   ref_phase1 'construct' then 'g1measures' on mw/  (weighted measures, sparse graphs)
%     mwd  ref_phase1 'construct' then 'g1measures' on mwd/ (weighted measures, the unthresholded graph)
%     cm   ref_phase1 'p2cmeasures' on cm/p2c/             (M76 binary, M77 weighted; cm/ is ref-p2c.yml's tree:
%                                                          phase1/, p103/ and p2c/ side by side)
%     nm   ref_nm on base/nm.json                          (randomisers, smallworldness)
%     nm4  ref_nm4 on base/nm4.json                        (sum/mean over dim 3, smallworldness, random_shuffle)
%     nm2  ref_nm2 on nm2/ (nm.json + nm2.json)            (small-world propensity under options a and b, the
%                                                          ruled reference being b = distance_wei, DEVIATIONS 33;
%                                                          plus battery 2's randperm records). ref_nm2 leaves a
%                                                          swp_local folder in its output folder; it is deleted
%                                                          right after the call, before anything is compared,
%                                                          hashed or uploaded, as ref-nm2.yml deletes it
%   The measures steps run their own constructions first, into the same output folder, so they work whether
%   g1measures builds its graphs from construct.json or reads the construct outputs; both calls are timed apart.
%
%   Outputs go to results/g2/n<n>/<family>/ (compared byte for byte between the two runs by gate/pair_gate.py;
%   the clean run's tree is what the draw uploads as its words).
%   Timing goes to results/session/timing/<role>.tsv and to the log, one line per call:
%     G2 <role> <step> <call> <seconds> <VmHWM kB>
%   It is outside the compared outputs, because times differ between runs.
%
%   A time only counts if the call returned words. After every call of the step has run and been timed, each
%   call's case-record file is read (graphvar-spec P0: "error" null or {identifier, message}, "outputs"; the
%   null-model records carry "error" only when there is one, and one environment record, "part" "env", which is
%   not a case and is not counted), and the log gets one line per call:
%     G2R <role> <step> <call> <file> <records> <returned>
%   A record RETURNED only when both hold: its "error" is absent or empty, AND its "outputs" is a non-empty object
%   (the field that carries the words, in the null-model records too). A record with no error but missing or empty
%   outputs, such as a truncated one, does not count. This is the same rule as firstblind/g2-timing/outcomes.py. If any call returned nothing (no file, no record, or every record
%   refused or empty), the step fails with G2:nothing_returned. Which cases refused, with their identifiers and
%   messages, is outcomes.py's per-case table. The null-model drivers time one call for the whole nm.json or
%   nm4.json (their records carry no time), so nm and nm4 have one time per step. Only the step fails: the workflow still runs the
%   later steps, so their times are still measured. Run 49406141318 timed refusals of ~170 bytes as measures.
kit = getenv('G2_KIT');
assert(~isempty(kit) && isfolder(kit), 'G2:kit', 'G2_KIT is not a folder');
assert(any(strcmp(role, {'clean', 'probed'})), 'G2:role', 'role must be clean or probed');
tok = regexp(step, '^(c|mb|mw|mwd|cm|nm|nm4|nm2)_(268|379)$', 'tokens', 'once');
assert(~isempty(tok), 'G2:step', 'unknown step');
family = tok{1};
n = tok{2};
bct = fullfile(getenv('RUNNER_TEMP'), 'bct', '2019_03_03_BCT');
gv = fullfile(getenv('RUNNER_TEMP'), 'gv', 'GraphVar_2.03a');
k = fullfile(kit, ['n' n]);
o = fullfile('results', 'g2', ['n' n], family);
if ~isfolder(o)
    mkdir(o);
end
switch family
    case 'c'
        calls = {'construct', @() ref_phase1(bct, fullfile(k, 'base'), o, 'construct'), 'construct.jsonl'};
    case {'mb', 'mw', 'mwd'}
        calls = {'construct', @() ref_phase1(bct, fullfile(k, family), o, 'construct'), 'construct.jsonl'; ...
                 'g1measures', @() ref_phase1(bct, fullfile(k, family), o, 'g1measures'), 'measures.jsonl'};
    case 'cm'
        calls = {'p2cmeasures', @() ref_phase1(bct, fullfile(k, 'cm', 'p2c'), o, 'p2cmeasures'), 'measures.jsonl'};
    case 'nm'
        calls = {'ref_nm', @() ref_nm(bct, gv, fullfile(k, 'base'), o), 'nm.jsonl'};
    case 'nm4'
        calls = {'ref_nm4', @() ref_nm4(bct, gv, fullfile(k, 'base'), o), 'nm4.jsonl'};
    case 'nm2'
        calls = {'ref_nm2', @() ref_nm2(bct, gv, fullfile(k, 'nm2'), o), 'nm2.jsonl'};
end
timing = fullfile('results', 'session', 'timing');
if ~isfolder(timing)
    mkdir(timing);
end
for i = 1:size(calls, 1)
    t = tic;
    feval(calls{i, 2});
    seconds = toc(t);
    line = sprintf('G2\t%s\t%s\t%s\t%.3f\t%s', role, step, calls{i, 1}, seconds, peak_kb());
    fid = fopen(fullfile(timing, [role '.tsv']), 'a');
    fprintf(fid, '%s\n', line);
    fclose(fid);
    fprintf('%s\n', line);
end
remove_swp_local(o);
nothing = {};
for i = 1:size(calls, 1)
    [records, returned] = count_returned(fullfile(o, calls{i, 3}));
    fprintf('G2R\t%s\t%s\t%s\t%s\t%d\t%d\n', role, step, calls{i, 1}, calls{i, 3}, records, returned);
    if returned == 0
        nothing{end + 1} = sprintf('%s (%d records)', calls{i, 1}, records); %#ok<AGROW>
    end
end
if ~isempty(nothing)
    error('G2:nothing_returned', 'step %s: no case returned words from %s', step, strjoin(nothing, ', '));
end
end

function [records, returned] = count_returned(file)
% Case records in FILE (one JSON object a line) and how many RETURNED: "error" absent or empty (null, [] or "") and
% "outputs" a non-empty object. A null-model environment record ("part" "env") is not a case and is skipped, so it
% cannot make a step whose every call refused look as if it returned. A line that is not JSON raises, which fails
% the step.
records = 0;
returned = 0;
if ~isfile(file)
    return;
end
lines = splitlines(string(fileread(file)));
for i = 1:numel(lines)
    if strlength(strtrim(lines(i))) == 0
        continue;
    end
    r = jsondecode(lines(i));
    if isstruct(r) && isscalar(r) && isfield(r, 'part') && isequal(r.part, 'env')
        continue;
    end
    records = records + 1;
    if isstruct(r) && isscalar(r) && (~isfield(r, 'error') || isempty(r.error)) && isfield(r, 'outputs') ...
            && isstruct(r.outputs) && ~isempty(fieldnames(r.outputs))
        returned = returned + 1;
    end
end
end

function remove_swp_local(o)
% ref_nm2's scratch folder in its output folder: removed from the path if it is on it, then deleted, so that it is
% never compared, hashed or uploaded (ref-nm2.yml: rm -rf results/nm2/swp_local before hashing). Outside the timing.
local = fullfile(o, 'swp_local');
if ~isfolder(local)
    return;
end
full = fullfile(pwd, local);
entries = strsplit(path, pathsep);
on = entries(strcmp(entries, full) | startsWith(entries, [full filesep]));
if ~isempty(on)
    rmpath(on{:});
end
rmdir(local, 's');
fprintf('G2X\tremoved %s\n', local);
end

function kb = peak_kb()
% VmHWM of this MATLAB process, in kB, as /proc/self/status reports it ('unknown' if it cannot be read).
kb = 'unknown';
try
    tok = regexp(fileread('/proc/self/status'), 'VmHWM:\s*(\d+)\s*kB', 'tokens', 'once');
    if ~isempty(tok)
        kb = tok{1};
    end
catch
end
end
