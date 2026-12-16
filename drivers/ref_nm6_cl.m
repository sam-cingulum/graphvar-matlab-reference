function ref_nm6_cl(bctDir, gvDir, inFile, outDir)
% nm6 part cl: [M, Q] = community_louvain(W, gamma) after rng(seed) with BCT 2019 first (part cl) and with GraphVar's
% own ext/BCT copy first (part clgv, same seed, default objective 'negative_asym'); after = rand(1, 4). With trace:
% the logged copy of BCT 2019's code (nm6_cl_logged, generated at run time by tools/nm6_make_logged.py) from the same seed.
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'cl');
G = nm6_util('graphs', q);
for c = nm6_util('cellify', q.cl)
    c = c{1};
    g = G(c.graph);
    W = nm6_util('W', g);
    emit_begin = nm6_util('newrec', [c.case '-begin'], 'begin');
    nm6_emit(out, emit_begin);

    rec = nm6_util('newrec', c.case, 'cl');
    rec.graph = c.graph; rec.gamma = c.gamma; rec.seed = c.seed;
    rec.notes.which = nm6_util('clean', which('community_louvain'), bctDir, gvDir);
    nm6_util('warn0');
    try
        rng(c.seed, 'twister');
        [M, Q] = community_louvain(W, c.gamma);
        after = rand(1, 4);
        rec.outputs.M = M; rec.outputs.Q = Q; rec.outputs.after = after;
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    if c.trace && ~isfield(rec, 'error')
        try
            rng(c.seed, 'twister');
            nm6_log('reset');
            [Mt, Qt] = nm6_cl_logged(W, c.gamma);
            after_t = rand(1, 4);
            tr = nm6_log('get');
            f = fieldnames(tr);
            for i = 1:numel(f), rec.outputs.(f{i}) = tr.(f{i}); end
            rec.outputs.Mt = Mt; rec.outputs.Qt = Qt; rec.outputs.after_t = after_t;
            rec.notes.same_as_bct = double(isequal(M, Mt) && isequaln(Q, Qt) && isequal(after, after_t));
        catch err
            rec.notes.trace_error = nm6_util('err', err);
        end
    end
    nm6_emit(out, rec);

    addpath(gvBCT);
    rec = nm6_util('newrec', [c.case '-gv'], 'clgv');
    rec.graph = c.graph; rec.gamma = c.gamma; rec.seed = c.seed;
    rec.notes.which = nm6_util('clean', which('community_louvain'), bctDir, gvDir);
    nm6_util('warn0');
    try
        rng(c.seed, 'twister');
        [M, Q] = community_louvain(W, c.gamma);
        after = rand(1, 4);
        rec.outputs.M = M; rec.outputs.Q = Q; rec.outputs.after = after;
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    rmpath(gvBCT);
    nm6_emit(out, rec);
end
end
