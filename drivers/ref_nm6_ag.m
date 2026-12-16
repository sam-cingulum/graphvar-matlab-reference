function ref_nm6_ag(bctDir, gvDir, inFile, outDir)
% nm6 part ag: agreement(ci) on an n x p matrix of labels, or on a p x 1 cell of n x 1 columns (as GraphVar's helper
% passes it), then partition_distance (part pd is a separate file).
[q, out] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'ag');
for c = nm6_util('cellify', q.ag)
    c = c{1};
    rec = nm6_util('newrec', c.case, 'ag');
    rec.n = c.n; rec.p = c.p; rec.kind = c.kind;
    rec.notes.which = nm6_util('clean', which('agreement'), bctDir, gvDir);
    nm6_util('warn0');
    try
        L = reshape(c.labels(:), c.n, c.p);
        if strcmp(c.kind, 'cell')
            ci = cell(c.p, 1);
            for j = 1:c.p
                ci{j} = L(:, j);
            end
        else
            ci = L;
        end
        D = agreement(ci);
        rec.outputs.D = D;
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    nm6_emit(out, rec);
end
end
