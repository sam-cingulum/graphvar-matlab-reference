function out = g3_rules(name, fh, W)
% G3 battery (P2-11 section 1.4, the 23 arm E M pairs; H3). Written only from the definitions of section 1.4 and the spec text they cite:
% P1-02 M06 to M10, M24, M32, M33; P1-03 sections 2, 5 and 8 (M44 to M48, M58, M59); DEVIATIONS 5, 6, 9 to 11, 14, 16, 17, 19, 20.
% Every sum is MATLAB's own sum of a vector (PR8a, P1-00). No negative or overflowing input is refused (P2-11 section 4.3 item 3).
% name is the wrapper name; fh is the original function's handle, used only by degrees_dir and strengths_dir (their third output).
% BCT 2019 functions are called by name and resolve to BCT 2019 (it is first on the path); none of them is a wrapper name.
W = full(W);
switch name
    case {'degrees_dir', 'strengths_dir'}          % rows 5, 6: third output, in plus out
        [~, ~, out] = fh(W);
    case 'get_components'                          % row 14: number of strongly connected components (P1-02 M24)
        out = comp_count(W);
    case 'charpath_B'                              % row 9
        out = cp(distance_bin(W), 1);
    case 'charpath_B_ecc'                          % row 11
        out = cp(distance_bin(W), 3);
    case 'charpath_B_radius'
        out = cp(distance_bin(W), 4);
    case 'charpath_B_diameter'
        out = cp(distance_bin(W), 5);
    case 'nodalpath_bin'                           % row 10 (P1-02 M07)
        out = nodal(distance_bin(W), false);
    case 'matching_ind_Min'                        % row 16: BCT matching_ind output k, then M + M.'
        out = mi(W, 1);
    case 'matching_ind_Mout'
        out = mi(W, 2);
    case 'matching_ind_Mall'
        out = mi(W, 3);
    case 'rich_club_bu2'                           % row 17 (P1-02 M32)
        out = rc_bin(W, false);
    case 'rich_club_bd2'                           % row 17 (P1-02 M33, P1-03 section 8)
        out = rc_bin(W, true);
    case 'cost_efficiency_relative_bin'            % row 19: the threshold is ignored
        out = efficiency_bin(W) - density_und(W);
    case 'cost_efficiency_relative_wei'
        out = efficiency_wei(W) - density_und(W);
    case 'charpath_W'                              % rows 9 to 11 (P1-03 M44 to M48)
        out = cp(distance_wei(lengths(W)), 1);
    case 'charpath_W_ecc'
        out = cp(distance_wei(lengths(W)), 3);
    case 'charpath_W_radius'
        out = cp(distance_wei(lengths(W)), 4);
    case 'charpath_W_diameter'
        out = cp(distance_wei(lengths(W)), 5);
    case 'nodalpath_wei'                           % P1-03 M45: the diagonal +0 is inside the sum, the count is c - 1
        out = nodal(distance_wei(lengths(W)), true);
    case 'rich_club_wu2'                           % rows 18, 20 (P1-03 section 5)
        out = rc_wei(W, false);
    case 'rich_club_wd2'
        out = rc_wei(W, true);
    otherwise
        error('g3:rules:name', 'g3_rules: no definition for %s', name);
end
end

function L = lengths(W)
% lengths 1 ./ W on the nonzero entries, 0 elsewhere (0 = no edge in BCT)
L = zeros(size(W));
idx = W ~= 0;
L(idx) = 1 ./ W(idx);
end

function out = cp(D, k)
% charpath(D, 0, 0): diagonal and infinite distances excluded; output k of [lambda, efficiency, ecc, radius, diameter]
[lam, ~, ecc, rad, dia] = charpath(D, 0, 0);
switch k
    case 1, out = lam;
    case 3, out = ecc;
    case 4, out = rad;
    otherwise, out = dia;
end
end

function out = nodal(D, withDiag)
% per node i: sum of the finite entries of row i (binary: off the diagonal; weighted: the diagonal +0 included, in ascending j) over
% their count (weighted: count minus one); 0/0 = NaN when the node reaches nothing. Output n x 1.
n = size(D, 1);
out = zeros(n, 1);
for i = 1:n
    r = D(i, :);
    if ~withDiag, r(i) = []; end
    r = r(isfinite(r));
    c = numel(r);
    if withDiag, c = c - 1; end
    out(i) = sum(r) / c;
end
end

function out = mi(W, k)
[a, b, c] = matching_ind(W);
switch k
    case 1, M = a;
    case 2, M = b;
    otherwise, M = c;
end
out = M + M.';
end

function out = comp_count(W)
% P1-02 M24: with no nonzero entry strictly below the diagonal, first symmetrise (A(i,j) = 1 if W(i,j) or W(j,i) is nonzero)
if nnz(tril(W, -1)) == 0
    A = (W ~= 0) | (W.' ~= 0);
else
    A = (W ~= 0);
end
bins = conncomp(digraph(double(A)), 'Type', 'strong');
out = double(max(bins));
end

function out = rc_bin(W, dir)
% P1-02 M32 (levels 1..n) and M33 (levels 1..2n-2, deg = in + out): R(k) = E_k / (N_k * (N_k - 1)), the product first, then one division
n = size(W, 1);
A = (W ~= 0);
deg = sum(A, 1);
K = n;
if dir
    deg = deg + sum(A, 2).';
    K = 2 * n - 2;
end
out = zeros(1, K);
for k = 1:K
    S = find(deg > k);
    Nk = numel(S);
    Ek = sum(sum(A(S, S)));
    out(k) = Ek / (Nk * (Nk - 1));
end
end

function out = rc_wei(W, dir)
% P1-03 section 5: deg = column counts of nonzero entries (plus row counts for the directed one); ranked = all n^2 entries, descending;
% level k: R = nodes with deg >= k, ascending; a = sum of S = W(R, R) in column-major order; E = nnz(S); b = sum of ranked(1..E); a / b
n = size(W, 1);
A = (W ~= 0);
deg = sum(A, 1);
K = n;
if dir
    deg = deg + sum(A, 2).';
    K = 2 * n - 2;
end
ranked = sort(W(:), 'descend');
out = zeros(1, K);
for k = 1:K
    R = find(deg >= k);
    S = W(R, R);
    a = sum(S(:));
    E = nnz(S);
    b = sum(ranked(1:E));
    out(k) = a / b;
end
end
