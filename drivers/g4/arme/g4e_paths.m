function out = g4e_paths(D, item, W)
% G4 battery, arm E body E5 (P2-12 section 4): the items built on a matrix of binary distances, on graphs where distance_bin is wrong.
% Written only from P1-02 M06 to M11 and M03, P1-03 section 6 (M62, M63) and DEVIATIONS rows 8 to 11 and 19, not from any toolbox file.
% D comes from g4e_dist_bin. W is read by M62 and M63 only, for the density.
n = size(D, 1);
fin = ~eye(n) & D < Inf;
switch item
    case 'M06'
        v = D(fin);
        out = sum(v) / numel(v);
    case 'M07'
        out = zeros(n, 1);
        for i = 1:n
            r = D(i, fin(i, :));
            out(i) = sum(r) / numel(r);
        end
    case 'M08'
        out = ecc(D, fin);
    case 'M09'
        out = min(ecc(D, fin));
    case 'M10'
        out = max(ecc(D, fin));
    case 'M11'
        out = eglob(D, fin);
    case {'M62', 'M63'}
        k = nnz(triu(full(W)));
        out = eglob(D, fin) - k / ((n * n - n) / 2);
    otherwise
        error('g4:paths:item', 'g4e_paths: no rule for %s', item);
end
end

function e = ecc(D, fin)
% M08: the largest finite distance off the diagonal of each row; NaN when a node reaches no other node. n x 1.
n = size(D, 1);
e = NaN(n, 1);
for i = 1:n
    if any(fin(i, :))
        e(i) = max(D(i, fin(i, :)));
    end
end
end

function s = eglob(D, fin)
% M11: the sum of all n^2 inverse distances in column-major order, the zeros included, over n^2 - n
n = size(D, 1);
E = zeros(n);
E(fin) = 1 ./ D(fin);
s = sum(E(:)) / (n * n - n);
end
