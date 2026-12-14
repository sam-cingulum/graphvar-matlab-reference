function effective_warmup(path)
% Fixed BLAS/LAPACK workload; no randomness, no probe, no setter. Run before the probe MEX is compiled or
% called (so MATLAB has mapped mkl.so and its wrapper libraries have filled their dispatch vectors) and again
% after the last probe and wrapper-target call; the two output files must be equal bytes (verify_effective.py),
% which is this gate's check that the instrumentation changed no word.
%
% Tiers 4 and 64 are the step (b) warm-up (run 46316546091): 4x4 A*B, A\r and chol, and the same at 64x64.
% In that run MATLAB's first DDOT and DGEQRF came only in the measured kernels, so the warm-up there left the
% ddot_ and dgeqrf_ wrapper vectors possibly unfilled. This warm-up therefore adds, at the same sizes as the
% step (b) kernels, dot(u,v) of 32768 elements (DDOT) and qr(x,0) of 256x96 (DGEQRF).
% The file holds every result word (binary64, little-endian): per tier A*B, A\r, chol; then dot; then Q and R.
words=cell(1,0);
for n=[4 64]
    a=reshape(mod(1:n^2,7),n,n)/7+(n+1)*eye(n);
    b=reshape(mod(1:n^2,5),n,n)/5;
    r=(mod(1:n,3).'-1)/3;
    t=reshape(mod(1:n^2,11)-5,n,n)/11;
    s=t+t.'+2*(n+1)*eye(n);
    words{end+1}=reshape(a*b,[],1); %#ok<AGROW>
    words{end+1}=reshape(a\r,[],1); %#ok<AGROW>
    words{end+1}=reshape(chol(s),[],1); %#ok<AGROW>
end
u=(mod(1:32768,101)-50)/101;
v=(mod(1:32768,107)-53)/107;
x=reshape(mod(1:256*96,113)-56,256,96)/113;
x(1:96,:)=x(1:96,:)+4*eye(96);
words{end+1}=reshape(dot(u,v),[],1);
[q,r]=qr(x,0);
words{end+1}=reshape(q,[],1);
words{end+1}=reshape(r,[],1);
payload=vertcat(words{:});
assert(isa(payload,'double') && isreal(payload) && numel(payload)==42085);
fid=fopen(path,'wb','ieee-le'); assert(fid>=0);
count=fwrite(fid,typecast(payload,'uint64'),'uint64');
status=fclose(fid);
assert(count==numel(payload) && status==0);
end
