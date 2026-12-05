#feature_extraction_tool.py

# === [Section 01] === #
# Python Library       #
# ==================== #



# === [Section 02] === #
# Python Other Files   #
# ==================== #

from class_tools import FeatureExtractor
from pathlib import Path

from trojanlist_to_nets import build_net_truth_csv
from trojan_detection import run_unsupervised_detection
    

# === [Section 03] === #
# Python Functions     #
# ==================== #

# Main Function
def main():
    #Local Variables
    CurrentOperation = "REGULAR"

    # Regular Operation
    base_dir = Path(__file__).resolve().parent
    inputs_dir = base_dir / "VerilogFiles"
    counter = 0
    files = ["design8.v", "design48.v", "design8free.v", "design48free.v", "s27.v", "s420.v"]
    while counter < len(files):
        if (CurrentOperation == "REGULAR"):
            #DEBUG COMMENT: UNDO LATER fName = input("Name of file: ")
            #c = float(input("contam: "))
            fName = files[counter]
            fName = inputs_dir / fName
            extractor = FeatureExtractor(fName)
            df = extractor.extract_features()
            print(f"Nets: {len(extractor.nets)}, PIs: {len(extractor.primary_inputs)}, POs: {len(extractor.primary_outputs)}, Gates: {len(extractor.gates)}")
            stem = fName.stem  # e.g., "design8" from "design8.v"
            df.to_csv(base_dir / "featureExtraction" / f"features_{stem}.txt", index=False)
            trojan_info_path = base_dir / "trojanTruthsSource" / f"Trojan_info_{stem}.txt"
            truth_csv_path = base_dir / "actual" / f"truth_{stem}.csv"
            if trojan_info_path.is_file():
                build_net_truth_csv(fName, trojan_info_path, truth_csv_path)
            else:
                print(f"\033[93mNo Trojan info file at {trojan_info_path}; skipping real.csv generation.\033[0m")
                truth_csv_path = None

            detected_path = base_dir / "predicted" / f"detected_{stem}.csv"
            detected_df = run_unsupervised_detection(
                netlist_path=fName,
                truth_csv=truth_csv_path,
                #contamination=c,
                clock_nets=getattr(extractor, "clock_nets", None),
                features_df = df
            )
            detected_df.to_csv(detected_path, index=False)
            print(f"Saved detections to: {detected_path}")
        counter += 1

    # Exit Program
    print("\033[93mTerminating Program\033[0m")
    from trojan_detection import get_methods_test
    test = get_methods_test()
    print(f"Contamination: {test.getC()}, Weight Value: {test.getW()}, Min anom score for trojan: {test.getM()}")
    return 0

# Start Main on Launch
if __name__ == "__main__":
    main()