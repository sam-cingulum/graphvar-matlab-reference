function ref_p207mf(bctDir, gvDir, mexDir, inDir, outDir, logDir, group)
% One group of the batteries ref-p207m, ref-p207f or their trial: four blocks in a row of inDir/blocks.txt (tools/gen_p207mf.py), group 1 being the first.
% Each block is one call of ref_p207d with an output folder of its own, outDir/bNN. A block that ends with an error doesn't stop the next one;
% after the last one a single error names the blocks that did. The first six arguments are those of ref_p207d.
all = splitlines(strtrim(fileread(fullfile(inDir, 'blocks.txt'))));
mine = 4 * (group - 1) + 1 : min(4 * group, numel(all));
if isempty(mine), error('ref_p207mf:group', 'there is no group %d', group); end
bad = {};
for k = mine
    b = all{k};
    t0 = tic;
    try
        f = dir(fullfile(inDir, b, 'p207d_*.json'));
        if numel(f) ~= 1, error('ref_p207mf:input', '%d input files', numel(f)); end
        ref_p207d(bctDir, gvDir, mexDir, fullfile(inDir, b), fullfile(outDir, b), logDir, f.name(7:end - 5));
    catch err
        bad{end + 1} = b; %#ok<AGROW>
        fprintf('block %s: %s: %s\n', b, err.identifier, err.message);
    end
    fprintf('block %s: %.1f s\n', b, toc(t0));
end
if ~isempty(bad), error('ref_p207mf:failed', 'group %d, blocks with an error: %s', group, strjoin(bad, ' ')); end
end
