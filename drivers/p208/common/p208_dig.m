function d = p208_dig(x)
% [numel, sum u, sum u .* mod(i, 251), sum u .* mod(i, 65521)] over u = the 16-bit halves of the binary64 words (little-endian halves, 1-based
% index i over the column-major words). Exact in binary64 for up to 10^5 words. A matrix's key in the eigen table.
% v2 (21 Dec 2026): u is forced to a column. MATLAB's typecast returns a ROW for a 1-by-1 input, and then u .* mod(idx, .) is a
% 4-by-4 matrix and the key came out 1-by-10 (run 50695535920: every Newman job with a singleton community). A key that is not
% 1-by-4 stops with p208:dig:keyShape. The calls are the plain ones that ran in run 50695535920 (lead review: no builtin(), which
% this harness has never run in MATLAB); ref_p208 records which() of each of them at the get points (notes.which_get).
x = double(x(:));
if isempty(x)
    d = [0 0 0 0];
    return
end
u = double(typecast(x, 'uint16'));
u = u(:);
idx = (1:numel(u))';
d = [numel(x), sum(u), sum(u .* mod(idx, 251)), sum(u .* mod(idx, 65521))];
if ~isequal(size(d), [1 4])
    error('p208:dig:keyShape', 'p208_dig: key of size %s for an input of %d words (expected 1x4)', mat2str(size(d)), numel(x));
end
end
