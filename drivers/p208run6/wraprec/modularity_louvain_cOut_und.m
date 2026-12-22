function varargout = modularity_louvain_cOut_und(varargin)
% P2-08 run 6, recording only: drivers/p208/wrap's same-name seeding wrapper (kind 'meas') with one line in front, which stores the call's
% first argument, as received, in P208.recW. It draws nothing, reseeds nothing, changes no value and reads nothing but its first argument;
% then it makes that wrapper's call with all arguments passed on as received. On the path only in an arm-G job with recW 1 (set_arm).
global P208O P208
P208.recW{end + 1} = varargin{1};
[varargout{1:max(nargout, 1)}] = p208_call('modularity_louvain_cOut_und', 'meas', P208O.modularity_louvain_cOut_und, nargout, varargin{:});
end
