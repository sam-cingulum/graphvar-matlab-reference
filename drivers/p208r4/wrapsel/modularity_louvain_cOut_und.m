function varargout = modularity_louvain_cOut_und(varargin)
% P2-08 run 4, arm-E GC2 only: drivers/p208/wrap's same-name seeding wrapper (kind 'meas'), plus one store: the call's first output C goes
% to P208.subjC{k}, k being the call's position in the job (a record, not a computation; design section 6.2 step 2, R29)
global P208O P208
[varargout{1:max(nargout, 1)}] = p208_call('modularity_louvain_cOut_und', 'meas', P208O.modularity_louvain_cOut_und, nargout, varargin{:});
P208.subjC{end + 1} = varargout{1};
end
