function g3_fn(ctx, prow)
% G3 battery driver, part fn (P2-11 section 3.8 point 1 and section 3.2 field fn_calls; the matrix as P2-10 section 2.1). Follows the spec
% wording only. MATLAB side only, timing smoke only. For each call id of the part: form the matrix a job would hand the item for the call's
% (set, subject, threshold, type) and the list of its pair (g3_input 'matrix'); then call the menu function fn of the row, GraphVar's own as
% the path resolves it, OUTSIDE CalcVars and with no wrapper folder on the path (ref_g3 adds none for this part), and record the returned
% words, or the error identifier and message, as one record per call. The forecast gives the engine's result for the same matrix and the two
% are compared word for word by the scorer; this file compares nothing.
% Reading of the spec where it is silent (each is listed for the lead): the weighted matrix is the one of weight rule 1 (absolute values; the
% kit generator's default of 18 Dec, so that K1 to K6 hold); the first output is requested (nargout 1, as an item's stored element is the
% function's return, P2-10 section 5); a function that declares two inputs (the cost-efficiency items) gets the threshold as the second; a
% dynamic set uses window 1.
q = ctx.q;
for k = 1:numel(prow.calls)
    c = [];
    for j = 1:numel(q.fn_calls)
        if strcmp(q.fn_calls{j}.id, prow.calls{k}), c = q.fn_calls{j}; end
    end
    if isempty(c), error('g3:fn:call', 'part %s lists call %s, which the kit does not have', prow.name, prow.calls{k}); end
    g3_record('emit', ctx.out, ctx.outDir, g3_record('new', [c.id '-begin'], 'begin'));
    rec = g3_record('new', c.id, 'fn');
    rec.notes.pair = c.pair;
    rec.notes.fn = c.fn;
    rec.notes.set = c.set;
    rec.notes.subject = c.subject;
    rec.notes.threshold = c.threshold;
    rec.notes.threshold_type = c.threshold_type;
    S = q.sets.(c.set);
    if c.subject < 1 || c.subject > numel(S.subjects)
        error('g3:fn:subject', 'call %s: subject numbers are 1-based positions in the set', c.id);
    end
    subj = g3_input('subject', ctx.kit, S, S.subjects{c.subject});
    A = g3_input('matrix', subj, c.threshold, c.threshold_type, [], c.pair.list, 1);
    rec.notes.input_contract = g3_input('contract', A);
    t0 = tic;
    try
        if nargin(c.fn) == 2
            r = feval(c.fn, A, str2double(c.threshold));
        else
            r = feval(c.fn, A);
        end
        if isnumeric(r) || islogical(r)
            rec.outputs.out = double(r);
        else
            rec.notes.out_class = class(r);
        end
    catch err
        rec.error = g3_record('errs', err);
    end
    secs = round(1000 * toc(t0)) / 1000;   % lead ruling E2: seconds never enter the record; they go to the timing file only
    rec.notes.which = g3_record('path', which(c.fn), ctx);
    g3_record('emit', ctx.out, ctx.outDir, rec);
    if ~isempty(ctx.role), g3_record('timing', ctx.role, prow.name, c.id, secs); end
end
end
