function nz2_log(name, args)
% Negative-zero battery 2: the log line of a recording wrapper (drivers/ref_negzero2.m writes the wrapper files). Called inside a try block by
% the wrapper, so nothing here can change what the item computes or returns. It reads the first argument of the call and appends one entry to
% the global NZ2.log: name, k (the call's number in the job), size, class, the counts of -0 words, +0 zeros and nonzero words, the digest of
% drivers/p210/common/p210_dig.m (count, sum of the 16-bit halves, index-weighted sum: the digest holds the sign of every zero) and, for up to
% 1,600 words, the words themselves as 16-digit hexadecimal text (num2hex keeps the sign of a zero). At most 60 entries are kept per job; NZ2.k
% counts every call.
global NZ2
NZ2.k = NZ2.k + 1;
if NZ2.k > 60, return; end
if isempty(args) || ~isnumeric(args{1}), return; end
W = args{1};
x = double(W(:));
e = struct('k', NZ2.k, 'name', name, 'sz', size(W), 'cls', class(W));
z = (x == 0);
e.nneg0 = nnz(z & (1 ./ x < 0));
e.npos0 = nnz(z) - e.nneg0;
e.nnz = numel(x) - nnz(z);
e.dig = p210_dig(x);
if numel(x) <= 1600 && ~isempty(x)
    e.words = cellstr(num2hex(x))';
end
NZ2.log{end + 1} = e;
end
