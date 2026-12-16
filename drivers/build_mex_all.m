function build_mex_all(outDir)
% Build every MEX file a battery B draw uses, once, in one step right after the gated MATLAB setup and before any part.
% A compile or link failure here is an error: the MATLAB session exits non-zero, the step fails, and no part runs.
%   probes/p207d/kp207d.c        parts env, stage, inv (ref_p207b)
%   probes/eig/kpeig{,2,3,4}.c   part eig268 (probe_eig6 compiles the same four again into its own folder)
% Everything lands in outDir/mex (the folder ref_p207b looks in). The folder is deleted before outputs are hashed.
% Each file is built exactly as the parts always built it: mex -R2018a against -lmwlapack -lmwblas.
mexDir = fullfile(outDir, 'mex');
if ~isfolder(mexDir), mkdir(mexDir); end
srcs = {fullfile('probes', 'p207d', 'kp207d.c'), fullfile('probes', 'eig', 'kpeig.c'), fullfile('probes', 'eig', 'kpeig2.c'), ...
        fullfile('probes', 'eig', 'kpeig3.c'), fullfile('probes', 'eig', 'kpeig4.c')};
for k = 1:numel(srcs)
    t = tic;
    if ~isfile(srcs{k}), error('build_mex_all:nosrc', 'missing MEX source %s', srcs{k}); end
    mex('-R2018a', '-silent', '-outdir', mexDir, srcs{k}, '-lmwlapack', '-lmwblas');
    [~, nm] = fileparts(srcs{k});
    fprintf('mex built: %s (%.1f s)\n', srcs{k}, toc(t));
    addpath(mexDir);
    if exist(nm, 'file') ~= 3, error('build_mex_all:notmex', '%s was built but %s is not a MEX on the path', srcs{k}, nm); end
end
% Load kp207d and call a few routines that touch libmwlapack and libmwblas, so a library that cannot be bound fails here.
if kp207d('ilaenv', 1, 'DGEHRD', ' ', 64, 1, 64, -1) < 1, error('build_mex_all:smoke', 'kp207d ilaenv returned a nonsense block size'); end
if kp207d('lange1', [1 -2; 3 4]) ~= 6, error('build_mex_all:smoke', 'kp207d lange1 did not return the 1-norm 6'); end
[LU, ip, info] = kp207d('getrf', [4 3; 6 3]); %#ok<ASGLU>
if info ~= 0, error('build_mex_all:smoke', 'kp207d getrf info %d', info); end
[wr, wi, VR, info] = kp207d('geev', [2 0; 0 3]); %#ok<ASGLU>
if info ~= 0 || ~isequal(sort(wr(:)).', [2 3]), error('build_mex_all:smoke', 'kp207d geev smoke failed'); end
[Zt, mm, info] = kp207d('trevc', [2 1; 0 3], eye(2), 'B'); %#ok<ASGLU>
if info ~= 0 || mm ~= 2, error('build_mex_all:smoke', 'kp207d trevc smoke failed (info %d, m %d)', info, mm); end
fprintf('build_mex_all: %d MEX files built and kp207d smoke calls passed\n', numel(srcs));
end
