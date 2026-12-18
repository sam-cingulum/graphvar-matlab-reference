function g3_step(role, step)
% G3 battery driver, one workflow step (P2-11 section 3.6 item 6, section 3.2 field parts and section 3.8; the form of firstblind/g2/g2_step.m).
% Follows the spec wording only. g3_step(ROLE, STEP) runs one part of the G3 kit: ROLE is 'clean' or 'probed' (the paired session,
% gate/session, calls this inside graph_session_clean or graph_session_probed, in the battery's own MATLAB process); STEP is the name of an entry of
% jobs.json "parts" (for example F4-268, F4u or fn), or 'env'. The kit is the folder in the environment variable G3_KIT; outputs go to
% results/g3/ (compared between the two runs by gate/pair_gate.py).
% Timing (outside the compared outputs, results/session/timing/<role>.tsv, one line per job, written by the driver; this file adds the part's
% own line, with the job named '*'): G3<TAB>role<TAB>part<TAB>job<TAB>seconds<TAB>VmHWM kB.
% A part that returned nothing fails with G3:nothing_returned (P2-11 section 3.6 item 6; G2's rule): after the part has run, its record file
% is read and a record RETURNED only when its "error" is absent or empty AND its "outputs" is a non-empty object. A begin record is not a
% case and is not counted. A job that stops at a dialog returns 0 and has outputs.res, so it counts; a job that raises has an error and does
% not. The step fails only when no record at all returned.
kit = getenv('G3_KIT');
assert(~isempty(kit) && isfolder(kit), 'G3:kit', 'G3_KIT is not a folder');
assert(any(strcmp(role, {'clean', 'probed'})), 'G3:role', 'role must be clean or probed');
assert(ischar(step) && ~isempty(regexp(step, '^[A-Za-z0-9_-]+$', 'once')), 'G3:step', 'a part name has letters, digits, underscore and hyphen only');
bct = fullfile(getenv('RUNNER_TEMP'), 'bct', '2019_03_03_BCT');
gv = fullfile(getenv('RUNNER_TEMP'), 'gv', 'GraphVar_2.03a');
o = fullfile('results', 'g3');
if ~isfolder(o), mkdir(o); end
t = tic;
ref_g3(bct, gv, kit, o, step, role);
g3_record('timing', role, step, '*', toc(t));
[records, returned] = count_returned(fullfile(o, ['g3_' step '.jsonl']));
fprintf('G3R\t%s\t%s\t%s\t%d\t%d\n', role, step, ['g3_' step '.jsonl'], records, returned);
if returned == 0
    error('G3:nothing_returned', 'part %s: no record returned words (%d records)', step, records);
end
end

function [records, returned] = count_returned(file)
records = 0;
returned = 0;
if ~isfile(file), return; end
lines = splitlines(string(fileread(file)));
for i = 1:numel(lines)
    if strlength(strtrim(lines(i))) == 0, continue; end
    r = jsondecode(lines(i));
    if isstruct(r) && isscalar(r) && isfield(r, 'part') && strcmp(r.part, 'begin'), continue; end
    records = records + 1;
    if isstruct(r) && isscalar(r) && (~isfield(r, 'error') || isempty(r.error)) && isfield(r, 'outputs') ...
            && isstruct(r.outputs) && ~isempty(fieldnames(r.outputs))
        returned = returned + 1;
    end
end
end
