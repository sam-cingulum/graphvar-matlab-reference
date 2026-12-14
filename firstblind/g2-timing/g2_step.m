function g2_step(role, step)
%G2_STEP  One step of the G2 TIMING SMOKE (not a firstblind, not scored).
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
%     cm   ref_phase1 'p2cmeasures' on base/               (M76 binary, M77 weighted)
%     nm   ref_nm on base/nm.json                          (randomisers, small-world propensity, smallworldness)
%     nm4  ref_nm4 on base/nm4.json                        (sum/mean over dim 3, smallworldness, random_shuffle)
%   The measures steps run their own constructions first, into the same output folder, so they work whether
%   g1measures builds its graphs from construct.json or reads the construct outputs; both calls are timed apart.
%
%   Outputs go to results/g2t/n<n>/<family>/ (compared byte for byte between the two runs by gate/pair_gate.py).
%   Timing goes to results/session/timing/<role>.tsv and to the log, one line per call:
%     G2T <role> <step> <call> <seconds> <VmHWM kB>
%   It is outside the compared outputs, because times differ between runs.
kit = getenv('G2T_KIT');
assert(~isempty(kit) && isfolder(kit), 'G2T:kit', 'G2T_KIT is not a folder');
assert(any(strcmp(role, {'clean', 'probed'})), 'G2T:role', 'role must be clean or probed');
tok = regexp(step, '^(c|mb|mw|mwd|cm|nm|nm4)_(268|379)$', 'tokens', 'once');
assert(~isempty(tok), 'G2T:step', 'unknown step');
family = tok{1};
n = tok{2};
bct = fullfile(getenv('RUNNER_TEMP'), 'bct', '2019_03_03_BCT');
gv = fullfile(getenv('RUNNER_TEMP'), 'gv', 'GraphVar_2.03a');
k = fullfile(kit, ['n' n]);
o = fullfile('results', 'g2t', ['n' n], family);
if ~isfolder(o)
    mkdir(o);
end
switch family
    case 'c'
        calls = {'construct', @() ref_phase1(bct, fullfile(k, 'base'), o, 'construct')};
    case {'mb', 'mw', 'mwd'}
        calls = {'construct', @() ref_phase1(bct, fullfile(k, family), o, 'construct'); ...
                 'g1measures', @() ref_phase1(bct, fullfile(k, family), o, 'g1measures')};
    case 'cm'
        calls = {'p2cmeasures', @() ref_phase1(bct, fullfile(k, 'base'), o, 'p2cmeasures')};
    case 'nm'
        calls = {'ref_nm', @() ref_nm(bct, gv, fullfile(k, 'base'), o)};
    case 'nm4'
        calls = {'ref_nm4', @() ref_nm4(bct, gv, fullfile(k, 'base'), o)};
end
timing = fullfile('results', 'session', 'timing');
if ~isfolder(timing)
    mkdir(timing);
end
for i = 1:size(calls, 1)
    t = tic;
    feval(calls{i, 2});
    seconds = toc(t);
    line = sprintf('G2T\t%s\t%s\t%s\t%.3f\t%s', role, step, calls{i, 1}, seconds, peak_kb());
    fid = fopen(fullfile(timing, [role '.tsv']), 'a');
    fprintf(fid, '%s\n', line);
    fclose(fid);
    fprintf('%s\n', line);
end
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
