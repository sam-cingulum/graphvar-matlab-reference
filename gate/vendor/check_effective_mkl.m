function [provider,dynamic] = check_effective_mkl(path)
% Early stop inside MATLAB; the workflow then re-checks every record with hash_loaded.py and
% verify_effective.py, which are the gate. Fail closed unless one mapped provider, strictly between
% same-provider checks, reports (owner rulings 29 and 30 Nov 2026):
%   mkl_serv_get_max_threads, mkl_serv_domain_get_max_threads for BLAS and LAPACK = 1 (internal getters;
%   MATLAB's mkl.so does not export the public MKL_Get_Max_Threads family),
%   mkl_serv_get_dynamic = 0 or 1 (returned, so the caller can require it unchanged across the phases),
%   MKL_CBWR_Get(BRANCH) and MKL_CBWR_Get(ALL) = MKL_CBWR_AUTO = 2 (the effective mode; the job's MKL_CBWR
%   label COMPATIBLE is only a label), and a version string naming oneMKL 2025.3 build 20251007.
% Lowercase or Fortran-only exports never satisfy the exact case-sensitive names.
required = {'mkl_serv_get_max_threads','1'; 'mkl_serv_domain_get_max_threads:BLAS','1'; ...
    'mkl_serv_domain_get_max_threads:LAPACK','1'; 'MKL_CBWR_Get:BRANCH','2'; 'MKL_CBWR_Get:ALL','2'};
text = fileread(path);
assert(~isempty(text) && text(end)==newline, 'Malformed effective MKL evidence');
lines = strsplit(text(1:end-1),newline,'CollapseDelimiters',false);
pre = []; post = []; seen = zeros(1,size(required,1)); providers = {}; dynamic = ''; version_seen = false;
for k = 1:numel(lines)
    row = strsplit(lines{k},char(9),'CollapseDelimiters',false);
    switch row{1}
        case {'query_unavailable','digest_unavailable','noload_unavailable'}
            error('Effective MKL evidence unavailable: %s',row{1});
        case 'provider_precheck'
            assert(isequal(row,{'provider_precheck','same_mapped_provider'}) && isempty(pre), ...
                'Unqualified effective MKL provider precheck');
            pre = k;
        case 'provider_postcheck'
            assert(isequal(row,{'provider_postcheck','same_mapped_provider'}) && isempty(post), ...
                'Unqualified effective MKL provider postcheck');
            post = k;
        case 'query'
            assert(numel(row)==4, 'Malformed effective MKL query');
            assert(~isempty(pre) && isempty(post), 'Effective MKL query outside checks');
            j = find(strcmp(required(:,1),row{2}));
            if ~isempty(j)
                assert(~seen(j), 'Duplicate effective MKL query %s',row{2});
                assert(strcmp(row{3},required{j,2}), 'Effective MKL %s=%s',row{2},row{3});
                seen(j) = k;
            elseif strcmp(row{2},'mkl_serv_get_dynamic')
                assert(any(strcmp(row{3},{'0','1'})) && isempty(dynamic), 'Effective MKL dynamic flag %s',row{3});
                dynamic = row{3};
            elseif strcmp(row{2},'MKL_Get_Version_String')
                assert(contains(row{3},'Version 2025.3-Product Build 20251007') && ~version_seen, ...
                    'Effective MKL version string is not the pinned build');
                version_seen = true;
            end
            providers{end+1} = row{4}; %#ok<AGROW>
    end
end
assert(all(seen) && ~isempty(dynamic) && version_seen && ~isempty(post), 'Missing effective MKL query or provider check');
assert(numel(unique(providers))==1, 'Mixed effective MKL providers');
provider = providers{1};
end
