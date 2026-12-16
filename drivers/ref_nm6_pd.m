function ref_nm6_pd(bctDir, gvDir, inFile, outDir)
% nm6 part pd: [VIn, MIn] = partition_distance(x, y) (BCT 2019) and, for vector pairs, GraphVar's ext/BCT copy.
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'pd');
for c = nm6_util('cellify', q.pd)
    c = c{1};
    one = isfield(c, 'one') && ~isempty(c.one) && c.one;
    orders = {'bct'};
    if ~one && c.shape(2) == 1 && c.shape(1) >= 1 && ~isfield(c, 'shape_y'), orders = {'bct', 'gv'}; end
    for oi = 1:numel(orders)
        order = orders{oi};
        suffix = '';
        if strcmp(order, 'gv'), addpath(gvBCT); suffix = '-gv'; end
        rec = nm6_util('newrec', [c.case suffix], 'pd');
        rec.order = order;
        rec.notes.which = nm6_util('clean', which('partition_distance'), bctDir, gvDir);
        nm6_util('warn0');
        try
            sx = c.shape(:).';
            X = reshape(c.x(:), sx(1), sx(2));
            if one
                [V, M] = partition_distance(X);
            else
                sy = sx;
                if isfield(c, 'shape_y'), sy = c.shape_y(:).'; end
                Y = reshape(c.y(:), sy(1), sy(2));
                [V, M] = partition_distance(X, Y);
            end
            rec.outputs.VIn = V; rec.outputs.MIn = M;
        catch err
            rec.error = nm6_util('err', err);
        end
        rec = nm6_util('warn1', rec);
        if strcmp(order, 'gv'), rmpath(gvBCT); end
        nm6_emit(out, rec);
    end
end
end
